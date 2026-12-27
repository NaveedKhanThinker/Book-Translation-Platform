Return ONLY valid JSON (no markdown fences, no commentary) representing a curated model registry for a scholarly book translation app using Anthropic, OpenAI, and Google Gemini.

Include only the latest active text/multimodal models in each performance tier. Exclude legacy, embedding, audio, video, TTS, and image-generation models. All prices MUST be standard API pricing in USD per 1 million tokens (base context tier).

Use this exact JSON schema:
{
  "updated_at": "YYYY-MM-DD",
  "providers": [
    {
      "provider": "anthropic",
      "models": [
        {"model_name": "Claude Opus 5.6", "model_id": "claude-opus-5-6", "pricing": {"input": 4.00, "output": 20.00, "cached_input": 0.20}}
      ]
    },
    {"provider": "openai", "models": []},
    {"provider": "google", "models": []}
  ]
}
