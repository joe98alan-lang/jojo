with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add handler methods after _show_page method
old_show_page_end = '''            except Exception:  # noqa: BLE001
                pass

    # Toast notification system (top-right, auto-dismiss)'''

new_show_page_end = '''            except Exception:  # noqa: BLE001
                pass

    def _save_draft(self):
        """Save current Make form as draft. Never raises."""
        try:
            draft = {
                "niche": self.niche.get(),
                "topic": self.topic.get(),
                "title": self.video_title.get(),
                "voice": self.voice_label.get(),
                "upload": self.upload.get(),
                "reels_upload": self.reels_upload.get(),
                "stagger": self.stagger.get(),
                "watermark": self.watermark.get(),
                "visual": self.visual.get(),
                "fast": self.fast.get(),
                "clips": self.clips_str.get(),
                "brand_handle": self.brand_handle.get(),
                "thumb_style": self.thumb_style.get(),
            }
            import json as _json
            DRAFT_FILE.write_text(_json.dumps(draft, indent=2))
            self._toast("Draft saved", "success")
        except Exception:  # noqa: BLE001
            self._toast("Save failed", "error")

    def _on_escape(self):
        """Escape key: stop current run or clear form. Never raises."""
        try:
            if self.worker and self.worker.is_alive():
                self.stop_event.set()
                self._toast("Stopping current run...", "warning")
            else:
                # Clear topic field
                self.topic.delete(0, "end")
                self._toast("Cleared", "info")
        except Exception:  # noqa: BLE001
            pass

    # Toast notification system (top-right, auto-dismiss)'''

content = content.replace(old_show_page_end, new_show_page_end)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added shortcut handlers')