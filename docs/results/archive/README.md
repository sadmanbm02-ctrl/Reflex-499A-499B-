# Archive: hosted-model pilots (superseded)

These three pilots (`pilot-gemini*.json` / `.md`, 1-2 December 2026) used Google's hosted Gemini 3.1 Flash-Lite on its free tier. After the supervisor's feedback that Reflex should not depend on a ready-made hosted model, the Gemini provider was removed from Reflex (version 0.2.0) and replaced by a local open-weight model (Qwen3 through Ollama) with our own schema-constrained decoding.

They are kept only as history, as a record of how a hosted model behaved (network-bound calls of about 1.1-1.5 s, quota errors on a free tier). **No number in the report or the presentation comes from these files.** The current pilots are in the parent folder (`pilot-local-*`).
