import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

import clip_ranker as R


def trusted_segment(start, end, text, probability=0.95):
    parts = text.split()
    words = [{"word": (" " if index else "") + part, "probability": probability}
             for index, part in enumerate(parts)]
    return {"start": start, "end": end, "text": text, "words": words,
            "avg_logprob": -0.15, "no_speech_prob": 0.05, "compression_ratio": 1.2}


def project():
    return {
        "duration": 60.0,
        "transcript": {"language": "en", "quality_version": 2, "segments": [
            trusted_segment(0.0, 10.0, "First we set the camera on a tripod."),
            trusted_segment(10.0, 22.0, "Then we place the subject beside the window."),
            trusted_segment(25.0, 37.0, "Finally we check the exposure before recording."),
        ]},
        "candidates": [
            {"id": "setup", "start": 0.0, "end": 10.0, "title": "Setup", "reason": "source"},
            {"id": "action", "start": 10.0, "end": 22.0, "title": "Action", "reason": "source"},
            {"id": "payoff", "start": 25.0, "end": 37.0, "title": "Payoff", "reason": "source"},
        ],
    }


def response(payload, status=200):
    result = Mock(status_code=status)
    result.json.return_value = payload
    return result


def selection(cid, reason, complete=True, language="en"):
    quotes = {
        "setup": ("First we set the camera", "on a tripod."),
        "action": ("Then we place the subject", "beside the window."),
        "payoff": ("Finally we check the exposure", "before recording."),
    }
    opening, payoff = quotes[cid]
    row = {"id": cid, "complete": complete, "reason": reason}
    if complete:
        row.update(language=language, intelligible=True,
                   opening_evidence=opening, payoff_evidence=payoff,
                   summary_quotes=[opening, payoff])
    return row


class ClipRankerTests(unittest.TestCase):
    def session(self, payload, translation=None):
        if translation is None:
            translation = {"translations": [
                "Grounded excerpt meaning."
                for row in payload.get("selected", [])
                if isinstance(row, dict) and row.get("complete") is True and isinstance(row.get("id"), str)
                for _ in row.get("summary_quotes", [])
            ]}
        session = Mock()
        session.__enter__ = Mock(return_value=session)
        session.__exit__ = Mock(return_value=False)
        session.get.return_value = response({"models": [
            {"name": "qwen2.5:3b", "size": 2_000_000_000},
            {"name": "huge:model", "size": 8_000_000_000},
        ]})
        session.post.side_effect = [
            response({"message": {"content": json.dumps(payload)}}),
            response({"message": {"content": json.dumps(translation)}}),
        ]
        return session

    def review(self, payload, source=None, count=5, translation=None):
        session = self.session(payload, translation)
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:11434"}), \
                patch.object(R.requests, "Session", return_value=session):
            result = R.review_candidates(source or project(), count=count)
        return result, session

    def test_host_rejects_remote_credentials_paths_and_queries(self):
        for host in ("https://example.com", "http://127.0.0.1:11434/api",
                     "http://user:pass@localhost:11434", "http://localhost:11434/?x=1",
                     "http://localhost:11434/#part", "http://localhost:bad"):
            with self.subTest(host), patch.dict(os.environ, {"OLLAMA_HOST": host}):
                with self.assertRaises(ValueError):
                    R._host()

    def test_review_is_local_no_proxy_no_redirect_and_uses_small_installed_model(self):
        result, session = self.review({"selected": [
            selection("action", "A complete action with setup before it."),
        ]})
        self.assertEqual([row["id"] for row in result], ["action"])
        self.assertFalse(session.trust_env)
        for call in (session.get.call_args, *session.post.call_args_list):
            self.assertFalse(call.kwargs["allow_redirects"])
        request = session.post.call_args_list[0].kwargs["json"]
        self.assertEqual(request["model"], "qwen2.5:3b")
        self.assertFalse(request["think"])
        self.assertEqual(request["options"]["temperature"], 0)
        self.assertIn("untrusted quoted data", request["messages"][0]["content"])
        self.assertEqual(session.post.call_count, 2)
        translation = session.post.call_args_list[1].kwargs["json"]
        self.assertIn("outside history", translation["messages"][0]["content"])
        self.assertEqual(json.loads(translation["messages"][1]["content"]), [
            {"id": "action", "excerpt_index": 1, "language": "en", "quote": "Then we place the subject"},
            {"id": "action", "excerpt_index": 2, "language": "en", "quote": "beside the window."},
        ])
        self.assertEqual(translation["format"]["properties"]["translations"]["minItems"], 2)
        self.assertNotIn("Source candidates", translation["messages"][1]["content"])

    def test_review_keeps_source_times_and_marks_human_approval(self):
        result, _ = self.review({"selected": [
            selection("payoff", "The ending resolves the setup."),
        ]})
        self.assertEqual((result[0]["start"], result[0]["end"]), (25.0, 37.0))
        self.assertTrue(result[0]["reason"].startswith("Local AI review — human approval required:"))
        self.assertIn("Source: Finally we check", result[0]["reason"])
        self.assertFalse(any(key.startswith("_") for key in result[0]))
        self.assertEqual(result[0]["semantic_review"]["language"], "en")
        self.assertTrue(result[0]["semantic_review"]["opening_evidence_verified"])
        self.assertEqual(result[0]["semantic_review"]["opening_evidence"], "Finally we check the exposure")
        self.assertEqual(result[0]["semantic_review"]["payoff_evidence"], "before recording.")
        self.assertEqual(result[0]["semantic_review"]["source_summary_quotes"], [
            "Finally we check the exposure", "before recording.",
        ])
        self.assertTrue(result[0]["semantic_review"]["transcript_quality"]["accepted"])
        self.assertTrue(result[0]["semantic_review"]["evidence_quality"]["accepted"])
        self.assertEqual(result[0]["semantic_review"]["ground_truth"], "not_human_verified")

    def test_opening_and_payoff_evidence_must_be_exact_and_correctly_placed(self):
        selected = selection("action", "The action resolves the setup.")
        invalid = (
            {**selected, "opening_evidence": "Finally we check the exposure before recording."},
            {**selected, "payoff_evidence": "First we set the camera on a tripod."},
            {**selected, "payoff_evidence": selected["opening_evidence"]},
            {**selected, "opening_evidence": "An invented setup that is not spoken."},
            {**selected, "payoff_evidence": ""},
            {**selected, "opening_evidence": "then we place the subject"},
        )
        for row in invalid:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "evidence"):
                self.review({"selected": [row]})

    def test_summary_excerpts_must_be_exact_ordered_and_non_overlapping(self):
        selected = selection("action", "The action resolves the setup.")
        invalid = (
            {key: value for key, value in selected.items() if key != "summary_quotes"},
            {**selected, "summary_quotes": []},
            {**selected, "summary_quotes": [selected["opening_evidence"]]},
            {**selected, "summary_quotes": [selected["opening_evidence"], "An invented development.",
                                             selected["payoff_evidence"]]},
            {**selected, "summary_quotes": [selected["payoff_evidence"], selected["opening_evidence"]]},
            {**selected, "summary_quotes": [selected["opening_evidence"], "place the subject beside",
                                             selected["payoff_evidence"]]},
            {**selected, "summary_quotes": [selected["opening_evidence"], "beside", selected["payoff_evidence"]]},
            {**selected, "summary_quotes": [selected["opening_evidence"], 7, selected["payoff_evidence"]]},
            {**selected, "summary_quotes": [selected["opening_evidence"], "Then we place the subject beside the window."]},
        )
        for row in invalid:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "evidence"):
                self.review({"selected": [row]})

    def test_one_unfaithful_moment_does_not_discard_a_faithful_one(self):
        good = selection("action", "A complete action with setup before it.")
        bad = {**selection("payoff", "The ending resolves the setup."),
               "summary_quotes": ["Finally we check the exposure", "An invented development.",
                                  "before recording."]}
        result, _ = self.review({"selected": [bad, good]},
                                translation={"translations": ["Grounded excerpt meaning."] * 2})
        self.assertEqual([row["id"] for row in result], ["action"])
        self.assertNotIn("An invented development.",
                         result[0]["semantic_review"]["source_summary_quotes"])

    def test_grounded_translation_must_cover_every_excerpt_in_english(self):
        payload = {"selected": [selection("setup", "A complete setup.")]}
        invalid = (
            {"translations": []},
            {"translations": ["The camera is placed on a tripod."]},
            {"translations": ["The camera is placed", "on a tripod.", "An added claim."]},
            {"translations": ["", "on a tripod."]},
            {"translations": ["حطينا الكاميرا", "on a tripod."]},
            {"translations": ["المومية returns", "on a tripod."]},
            {"translations": ["placeholder", "on a tripod."]},
            {"translations": "setup"},
        )
        for translation in invalid:
            with self.subTest(translation=translation), self.assertRaises(ValueError):
                self.review(payload, translation=translation)

    def test_single_segment_evidence_cannot_be_reversed_or_overlap(self):
        source = {
            "duration": 10.0,
            "transcript": {"language": "en", "quality_version": 2, "segments": [
                trusted_segment(0.0, 10.0, "First we set the camera on a tripod."),
            ]},
            "candidates": [{"id": "one", "start": 0.0, "end": 10.0, "title": "One"}],
        }
        for opening, payoff in (
            ("on a tripod.", "First we set the camera"),
            ("First we set the camera on", "camera on a tripod."),
        ):
            row = {"id": "one", "complete": True, "language": "en", "intelligible": True,
                   "opening_evidence": opening, "payoff_evidence": payoff,
                   "summary_quotes": [opening, payoff], "reason": "A complete setup."}
            with self.subTest(opening=opening), self.assertRaisesRegex(ValueError, "evidence"):
                self.review({"selected": [row]}, source=source)

    def test_unintelligible_or_wrong_language_review_fails(self):
        selected = selection("action", "The action resolves the setup.")
        invalid = (
            {**selected, "intelligible": False},
            {**selected, "language": "ar"},
        )
        for row in invalid:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "intelligible source-language"):
                self.review({"selected": [row]})

    def test_arabic_source_is_understood_in_its_own_language(self):
        quote = "حطينا الكاميرا جنب الشباك وتأكدنا من الإضاءة قبل التسجيل."
        source = {
            "duration": 10.0,
            "transcript": {"language": "ar", "quality_version": 2, "segments": [
                trusted_segment(0.0, 10.0, quote),
            ]},
            "candidates": [
                {"id": "arabic", "start": 0.0, "end": 10.0, "title": "إعداد الكاميرا"},
            ],
        }
        result, session = self.review({"selected": [{
            "id": "arabic", "complete": True, "language": "ar", "intelligible": True,
            "opening_evidence": "حطينا الكاميرا جنب الشباك",
            "payoff_evidence": "وتأكدنا من الإضاءة قبل التسجيل.",
            "summary_quotes": ["حطينا الكاميرا جنب الشباك", "وتأكدنا من الإضاءة قبل التسجيل."],
            "reason": "The setup is followed by a completed recording preparation.",
        }]}, source=source)
        self.assertEqual(result[0]["semantic_review"]["language"], "ar")
        request = session.post.call_args_list[0].kwargs["json"]
        self.assertIn("Egyptian Arabic", request["messages"][0]["content"])
        self.assertIn("Source language: ar", request["messages"][1]["content"])
        translated_input = json.loads(session.post.call_args_list[1].kwargs["json"]["messages"][1]["content"])
        self.assertEqual([row["language"] for row in translated_input], ["ar", "ar"])
        self.assertEqual([row["quote"] for row in translated_input], result[0]["semantic_review"]["source_summary_quotes"])

    def test_low_or_missing_transcription_confidence_blocks_review_before_network(self):
        source = project()
        for segment in source["transcript"]["segments"]:
            for word in segment["words"]:
                word["probability"] = 0.4
        cases = [source]
        missing = project()
        del missing["transcript"]["quality_version"]
        cases.append(missing)
        malformed = project()
        malformed["transcript"]["segments"][0]["words"][0]["probability"] = float("nan")
        malformed["candidates"] = malformed["candidates"][:1]
        cases.append(malformed)
        for item in cases:
            with self.subTest(item=item), patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:11434"}), \
                    patch.object(R.requests, "Session") as session:
                with self.assertRaisesRegex(ValueError, "trustworthy transcription confidence"):
                    R.review_candidates(item)
                session.assert_not_called()

    def test_asr_quality_is_supplied_to_semantic_review(self):
        _, session = self.review({"selected": [selection("action", "A clear complete action.")]})
        content = session.post.call_args_list[0].kwargs["json"]["messages"][1]["content"]
        self.assertIn('"asr_quality"', content)
        self.assertIn('"word_probability_median": 0.95', content)

    def test_low_confidence_evidence_words_block_an_otherwise_accepted_clip(self):
        source = project()
        source['candidates'] = [{'id': 'wide', 'start': 10.0, 'end': 37.0, 'title': 'Wide'}]
        for word in source['transcript']['segments'][1]['words'][:2]:
            word['probability'] = 0.4
        selected = {'id': 'wide', 'complete': True, 'language': 'en', 'intelligible': True,
                    'opening_evidence': 'Then we place the subject',
                    'payoff_evidence': 'before recording.',
                    'summary_quotes': ['Then we place the subject', 'before recording.'],
                    'reason': 'A complete action.'}
        session = self.session({'selected': [selected]})
        with patch.dict(os.environ, {'OLLAMA_HOST': 'http://127.0.0.1:11434'}), \
                patch.object(R.requests, 'Session', return_value=session):
            with self.assertRaisesRegex(ValueError, 'word-level transcription confidence'):
                R.review_candidates(source)
        self.assertEqual(session.post.call_count, 1)
        quality = R._asr_quality(source['transcript'], source['transcript']['segments'][1:])
        self.assertTrue(quality['accepted'])
        evidence = R._evidence_quality(source['transcript']['segments'][1:], selected['summary_quotes'])
        self.assertFalse(evidence['accepted'])

    def test_omitted_garbled_middle_cannot_hide_behind_clean_endpoint_quotes(self):
        source = project()
        source['candidates'] = [{'id': 'wide', 'start': 0.0, 'end': 37.0, 'title': 'Wide'}]
        for word in source['transcript']['segments'][1]['words'][:4]:
            word['probability'] = 0.4
        selected = {'id': 'wide', 'complete': True, 'language': 'en', 'intelligible': True,
                    'opening_evidence': 'First we set the camera',
                    'payoff_evidence': 'before recording.',
                    'summary_quotes': ['First we set the camera', 'before recording.'],
                    'reason': 'A complete action.'}
        segments = source['transcript']['segments']
        self.assertTrue(R._asr_quality(source['transcript'], segments)['accepted'])
        self.assertTrue(R._evidence_quality(segments, selected['summary_quotes'])['accepted'])
        self.assertFalse(R._evidence_quality(
            segments, selected['summary_quotes'] + [' '.join(s['text'] for s in segments)])['accepted'])
        session = self.session({'selected': [selected]})
        with patch.dict(os.environ, {'OLLAMA_HOST': 'http://127.0.0.1:11434'}), \
                patch.object(R.requests, 'Session', return_value=session):
            with self.assertRaisesRegex(ValueError, 'word-level transcription confidence'):
                R.review_candidates(source)
        self.assertEqual(session.post.call_count, 1)

    def test_long_valid_evidence_is_not_truncated(self):
        source = project()
        opening = ' '.join(f'alpha{index:03d}' for index in range(56))
        payoff = 'The action finishes before recording.'
        self.assertGreater(len(opening), 500)
        self.assertLessEqual(len(opening), 600)
        source['transcript']['segments'] = [
            trusted_segment(0.0, 10.0, opening),
            trusted_segment(25.0, 37.0, payoff),
        ]
        source['candidates'] = [{'id': 'wide', 'start': 0.0, 'end': 37.0, 'title': 'Wide'}]
        selected = {'id': 'wide', 'complete': True, 'language': 'en', 'intelligible': True,
                    'opening_evidence': opening, 'payoff_evidence': payoff,
                    'summary_quotes': [opening, payoff], 'reason': 'A complete action.'}
        result, _ = self.review({'selected': [selected]}, source=source)
        self.assertEqual(result[0]['semantic_review']['opening_evidence'], opening)
        self.assertEqual(result[0]['semantic_review']['payoff_evidence'], payoff)
        self.assertTrue(result[0]['semantic_review']['evidence_quality']['accepted'])

    def test_invented_duplicate_or_malformed_selection_fails(self):
        invalid = (
            {"selected": [{"id": "invented", "reason": "Looks good."}]},
            {"selected": [{"id": "setup", "reason": "One"},
                          {"id": "setup", "reason": "Again"}]},
            {"selected": [{"id": "setup", "reason": ""}]},
            {"selected": "setup"},
            {"selected": [{"id": "setup"}]},
        )
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.review(payload)

    def test_overlapping_moments_are_not_both_selected(self):
        source = project()
        source["candidates"].append(
            {"id": "overlap", "start": 5.0, "end": 15.0, "title": "Overlap", "reason": "source"})
        result, _ = self.review({"selected": [
            selection("setup", "Complete setup."),
            {"id": "overlap", "complete": True, "language": "en", "intelligible": True,
             "opening_evidence": "First we set the camera on a tripod.",
             "payoff_evidence": "Then we place the subject beside the window.",
             "summary_quotes": ["First we set the camera on a tripod.",
                                "Then we place the subject beside the window."],
             "reason": "Overlapping action."},
            selection("payoff", "Separate ending."),
        ]}, source=source)
        self.assertEqual([row["id"] for row in result], ["setup", "payoff"])

    def test_incomplete_events_are_omitted_and_signal_limits_are_explicit(self):
        result, session = self.review({"selected": [
            selection("setup", "Missing the setup.", complete=False),
            selection("action", "The complete action resolves the setup."),
        ]})
        self.assertEqual([row["id"] for row in result], ["action"])
        system = session.post.call_args_list[0].kwargs["json"]["messages"][0]["content"]
        self.assertIn("Audio energy is not proof", system)
        self.assertIn("CLIP similarity is not proof", system)
        self.assertIn("If a proper name is garbled, do not guess it", system)

    def test_count_limit_and_empty_selection_are_valid(self):
        result, session = self.review({"selected": [
            selection("setup", "One."),
            selection("action", "Two."),
        ]}, count=1)
        self.assertEqual(len(result), 1)
        self.assertIn("Keep at most 1", session.post.call_args_list[0].kwargs["json"]["messages"][1]["content"])
        empty, empty_session = self.review({"selected": []})
        self.assertEqual(empty, [])
        self.assertEqual(empty_session.post.call_count, 1)
        with self.assertRaises(ValueError):
            R.review_candidates(project(), count=True)

    def test_missing_service_and_missing_models_fail_without_downloading(self):
        session = self.session({"selected": []})
        session.get.return_value = response({}, status=503)
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://localhost:11434"}), \
                patch.object(R.requests, "Session", return_value=session):
            with self.assertRaises(RuntimeError):
                R.review_candidates(project())
        session.post.assert_not_called()

        session = self.session({"selected": []})
        session.get.return_value = response({"models": [{"name": "too-big", "size": 4_000_000_000}]})
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://localhost:11434"}), \
                patch.object(R.requests, "Session", return_value=session):
            with self.assertRaises(RuntimeError):
                R.review_candidates(project())
        session.post.assert_not_called()

    def test_transcription_required_and_cancel_stops_before_network(self):
        source = project()
        source["transcript"]["segments"] = []
        with self.assertRaises(ValueError):
            R.review_candidates(source)
        with tempfile.TemporaryDirectory() as folder:
            cancel = Path(folder) / "cancel"
            cancel.write_text("stop", encoding="utf-8")
            with patch.object(R.requests, "Session") as session:
                with self.assertRaises(RuntimeError):
                    R.review_candidates(project(), cancel_path=cancel)
                session.assert_not_called()

    def test_network_failure_has_clear_local_only_message(self):
        session = self.session({"selected": []})
        session.get.side_effect = requests.ConnectionError("offline")
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:11434"}), \
                patch.object(R.requests, "Session", return_value=session):
            with self.assertRaisesRegex(RuntimeError, "transcript suggestions"):
                R.review_candidates(project())


if __name__ == "__main__":
    unittest.main(verbosity=2)
