import soundfile as sf
from kokoro_onnx import Kokoro

model = Kokoro(
    "models/kokoro/kokoro-v1.0.onnx",
    "models/kokoro/voices-v1.0.bin",
)

audio, sample_rate = model.create(
    "Hello, I am Cleo. How can I help you today?",
    voice="af_heart",
    speed=1.0,
    lang="en-us",
)

sf.write("af_heart_preview.wav", audio, sample_rate)
print("Created af_heart_preview.wav")