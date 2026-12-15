# The assistant's local model

Qwen2.5-Coder 3B Instruct (4-bit, Q4_K_M, 2.1 GB), served by [Ollama](https://ollama.com). The chat assistant uses it
only when Gemini cannot answer.

The chat tries, in this order:

1. Gemini with `GEMINI_API_KEY`.
2. Gemini with each key in `GEMINI_FALLBACK_API_KEYS`, when a key runs out of quota or is refused.
3. This model on Ollama, when every key has failed.
4. The rule-based helper in the browser, when the model fails too (Ollama not running, or no usable answer).

## Set it up

1. Install Ollama from https://ollama.com/download and start it. On Windows it starts with Windows from then on.
2. Run `python ml/raw_model/setup_ollama.py`. It downloads the model file into this folder, checks its SHA-256,
   creates the Ollama model `terralink-qwen` from `Modelfile`, and asks it one test question.
3. In `server/.env`, set `OLLAMA_URL=http://host.docker.internal:11434` when the API runs in Docker, or
   `http://127.0.0.1:11434` when it runs straight on the machine. Then restart the API.

`python ml/raw_model/setup_ollama.py --check` tests the model again without downloading anything.

## What is in this folder

| File | What it is |
| --- | --- |
| `qwen2.5-coder-3b-instruct-q4_k_m.gguf` | The model. Downloaded by the setup script; git ignores it. |
| `Modelfile` | How Ollama runs it: Qwen's chat format, temperature 0, a 4,096-token context. |
| `setup_ollama.py` | Download, check, `ollama create`, test. Python standard library only. |

Ollama copies the model into its own store, so both copies take about 4.2 GB. Once the setup has run you can delete the
`.gguf` here; the script downloads it again when needed.

## What to expect

- **Speed.** On a laptop i3-10110U with no graphics card: about 50 seconds for the first question of a role, then
  about 15 seconds. Ollama loads the model on the first question and unloads it after 10 minutes without one.
- **Answers.** A 3B model writes worse SQL than Gemini, so more questions end with "could not build a valid query".
  Its SQL goes through the same SQL guard and read-only database views as Gemini's. It can fail a question, but it
  cannot see more than the person's role allows.
- **Documents.** Questions about the document library still need Gemini: the document search turns the question into
  a vector with Gemini.
- **Privacy.** It gets the same redacted prompt as Gemini, and nothing leaves the machine.

## If the API cannot reach Ollama

On Windows and Mac, Docker Desktop passes `host.docker.internal` to the machine itself. On a Linux server, Ollama
listens on 127.0.0.1 only, which a container cannot reach. Set `OLLAMA_HOST=0.0.0.0:11434` for the Ollama service and
restart it. Keep port 11434 closed to the internet in the firewall, because Ollama has no login.

## Licence

Qwen Research License: research and non-commercial use only. TerraLink is used non-commercially.
