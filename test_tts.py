import asyncio
from pathlib import Path
from tts_engine import generate_audio_with_background

test_script = [
    {"text": "Stop trying to make money with generic AI prompts.", "section": "hook"},
    {"text": "The real money is in the AI Agency model.", "section": "hook"},
    {"text": "Here is the 3-step blueprint to start one today.", "section": "method"},
    {"text": "Step 1: Pick a boring business with a terrible website.", "section": "step"},
    {"text": "Step 2: Build them an AI lead system in 24 hours.", "section": "step"},
    {"text": "Step 3: Charge a monthly retainer for managing it.", "section": "step"},
    {"text": "One client went from 2 to 47 leads per month.", "section": "proof"},
    {"text": "Comment SYSTEM below for my exact tools.", "section": "cta"}
]

async def test():
    await generate_audio_with_background(
        test_script, 
        str(Path(__file__).resolve().parent / "assets" / "audio" / "test_production.mp3"),
        niche="finance"
    )
    print("Test audio generated successfully!")

asyncio.run(test())