# LLM Chat

A terminal chatbot that runs a vision-capable language model entirely on your Mac. You can send text, attach images, and change the model's settings as you chat.

## Quick start

Double-click **LLM Chat.app** or **LLM Chat.command**, or run it from a terminal in this folder:

```bash
conda activate llm_chat_env
python chat.py
```

Wait for `Ready`, then type a message and press Enter.

```text
You> /image input1.jpg
Attached to your next message: input1.jpg
You> What is this person holding?
```

If you started **LLM Chat.app**, drag the image in after typing `/image ` instead: the app starts in your home folder, so it won't find `input1.jpg` by name alone.

The first run downloads about 3.4 GB of model files. To set it up on another Mac, see [Installation](#installation).

## The model

The app runs **Huihui-Qwen3.5-4B-abliterated**, a 4-billion-parameter model that accepts text and images and replies in text.

| Stage | Source | What it is |
|---|---|---|
| Base model | [Qwen/Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | The original model |
| Modified model | [huihui-ai/Huihui-Qwen3.5-4B-abliterated](https://huggingface.co/huihui-ai/Huihui-Qwen3.5-4B-abliterated) | Fine-tuned to remove most refusals; only the text part was changed |
| Files the app uses | [mradermacher/Huihui-Qwen3.5-4B-abliterated-GGUF](https://huggingface.co/mradermacher/Huihui-Qwen3.5-4B-abliterated-GGUF) | The modified model converted to GGUF |

It loads two files from the last repository:

- **Language model** (`Q4_K_M`, 2.7 GB): compressed to roughly 4 bits per weight.
- **Vision projector** (`mmproj-f16`, 0.7 GB): lets the language model read images.

[llama.cpp](https://github.com/ggml-org/llama.cpp) runs both on the Mac's GPU, through the `llama-cpp-python` package. All three repositories list the Apache 2.0 license.

> **Reduced safety filtering.** "Abliterated" means the model's tendency to refuse requests has been deliberately removed. It can produce offensive, harmful or inappropriate content. Review its output before using it, and don't put it in front of the public or children.

## Chat commands

Anything that doesn't start with `/` is sent to the model.

| Command | What it does | Example |
|---|---|---|
| `/image PATH [PATH ...]` | Attach images to your next message | `/image cat.jpg "my dog.png"` |
| `/image clear` | Remove images you haven't sent yet | `/image clear` |
| `/system TEXT` | Set standing instructions for the model | `/system Answer in one sentence.` |
| `/system` | Show the current instructions | `/system` |
| `/system clear` | Remove the instructions | `/system clear` |
| `/settings` | Show every setting and its value | `/settings` |
| `/SETTING VALUE` | Change a setting (see below) | `/temperature 0.3` |
| `/SETTING auto` | Return a setting to its default | `/temperature auto` |
| `/reset` | Forget the conversation and unsent images; settings and system prompt are kept | `/reset` |
| `/help` | List the commands | `/help` |
| `/quit` | Exit | `/quit` |

| Key | What it does |
|---|---|
| Ctrl-C | Stop the current reply |
| Ctrl-D | Exit |
| Up arrow | Bring back earlier input |

## Settings

Some defaults depend on whether thinking is on.

| Setting | Default | Default with thinking | Allowed | What it does |
|---|---|---|---|---|
| `thinking` | `off` | | `on`, `off` | Reason step by step before answering |
| `max_tokens` | 1024 | 4096 | 1 or more | Longest reply, including any thinking |
| `temperature` | 0.7 | 1.0 | 0 or more | Randomness; 0 always picks the likeliest token |
| `top_p` | 0.8 | 0.95 | 0 to 1 | Sample from the likeliest tokens that add up to this probability |
| `top_k` | 20 | 20 | 0 or more | Sample from this many of the likeliest tokens; 0 means no limit |
| `min_p` | 0.0 | 0.0 | 0 to 1 | Drop tokens less likely than this fraction of the top one |
| `presence_penalty` | 1.5 | 1.5 | -2 to 2 | Discourage tokens that have already appeared |
| `repeat_penalty` | 1.0 | 1.0 | 0.01 or more | Penalise repeated tokens; 1 means off |
| `seed` | random | random | 0 to 4294967295 | Fix this to make replies repeatable |
| `max_image_side` | 1024 | 1024 | 32 or more | Shrink images to this many pixels on the longest side |

A token is a word or part of a word. The sampling defaults are the values Qwen recommends.

### Setting options at launch

Every setting is also a launch option, written with dashes. Three more options can only be set at launch:

| Option | Default | What it does |
|---|---|---|
| `--system TEXT` | none | Start with a system prompt (can be changed later with `/system`) |
| `--quant NAME` | `Q4_K_M` | Which compressed version of the language model to load |
| `--context TOKENS` | 16384 | How much conversation the model can hold at once |

`python chat.py --help` lists them all.

## Examples

**Work through a problem.** The reasoning appears first, then the answer.

```text
You> /thinking on
You> A train leaves at 14:35 and arrives at 17:10. How long is the journey?
```

**Compare two images.**

```text
You> /image before.png after.png
You> What changed between these?
```

**Read small text in an image.** Set the size before attaching the image.

```text
You> /max_image_side 2048
You> /image receipt.jpg
You> What is the total?
```

**Get focused, repeatable answers.**

```bash
python chat.py --temperature 0 --system "Answer in one sentence."
```

**Get more varied writing.**

```bash
python chat.py --temperature 1.1 --top-p 0.95 --max-tokens 2000
```

**Use a higher-quality version of the model.** This downloads another 4.5 GB the first time.

```bash
python chat.py --quant Q8_0
```

## Good to know

**Accuracy**
- This is a small model and makes confident mistakes, including describing things that aren't in an image. Check anything that matters.
- With images, thinking mode can go round in circles and run out of tokens before it answers. Leave it off unless you need it.

**Images**
- JPEG, PNG and WebP work. Convert iPhone HEIC photos first.
- You can drag files into the terminal after typing `/image `.
- Larger images are slower. On an M1 Pro, a one-sentence answer about a photo took about 4 seconds at 1024 px and 27 seconds at 2048 px.
- Images stay in the conversation and are processed again for every message. Use `/reset` when you've finished with them.

**Conversations**
- When a conversation no longer fits the context window, the oldest messages are dropped and the app tells you.
- If a reply is cut off, raise `max_tokens`. If it was cut off or stopped before an answer began, that message isn't added to the conversation, but its images stay attached so you can try again.
- Conversations aren't saved. They're gone when you exit.
- Pasted text can span several lines and isn't sent until you press Enter. This needs a Python built with GNU Readline, which `llm_chat_env` has.

**Privacy and resources**
- Messages and images are processed on your Mac and never uploaded. The app contacts Hugging Face only to download the model files and check for updates to them.
- After the first download, it works offline, but spends about 45 seconds retrying the connection and printing warnings before it starts. To skip that, run `HF_HUB_OFFLINE=1 python chat.py`.
- Expect it to use about 3.5 GB of memory with the default model.

## Installation

You need a Mac with Apple silicon and [conda](https://docs.conda.io/).

In this folder, run:

```bash
conda create -n llm_chat_env python=3.12
conda activate llm_chat_env
pip install -r requirements.txt
```

This recreates the original environment with the same package versions, and takes up about 1 GB. It includes PyTorch and Transformers, so you can run other language models too. For a smaller environment (about 200 MB) that only runs the chatbot, replace the last command with:

```bash
pip install --prefer-binary "llama-cpp-python==0.3.38" "huggingface_hub==0.36.2" "pillow==13.0.0" \
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/metal
```

Then start the app as shown in [Quick start](#quick-start).

**LLM Chat.command** expects the environment at `~/opt/anaconda3/envs/llm_chat_env`. If yours is elsewhere, change the `PYTHON` line near the top of the file. Keep it in the same folder as `chat.py`; to start it from somewhere else, make an alias.

## Building the app

`build_app.sh` creates and signs **LLM Chat.app**, using `logo.png` as its icon:

```bash
./build_app.sh                          # build it in this folder
./build_app.sh --output /Applications   # build it in Applications
./build_app.sh --help                   # list the options
```

Then double-click the app. It opens a Terminal window and starts the chatbot there.

- **Rebuild after changes.** The app contains its own copies of `chat.py` and `LLM Chat.command`, so run the script again after changing either of them or the logo. It takes about a second and replaces the previous version.
- **Use a square PNG for the logo**, at least 1024 x 1024 pixels. A logo that isn't square gets transparent padding, or black bars if the image has no transparency.
- **It can be moved anywhere on this Mac**, but it still needs the `llm_chat_env` environment described above. If you change the `PYTHON` line in `LLM Chat.command`, rebuild the app.
- **It starts in your home folder**, so give `/image` a full path or one starting with `~`, such as `/image ~/Desktop/photo.jpg`, or drag the file in.
- **The signature is for this Mac only.** By default it's an ad hoc signature, which needs no certificate. To use a certificate from your keychain, add `--identity "NAME"`; `security find-identity -v -p codesigning` lists the ones you have. An Apple Development certificate puts your name in the app and doesn't prevent warnings on other Macs. Other people can only open the app without security warnings if it's signed with a Developer ID certificate and notarized by Apple, which this script doesn't do.

## Files

| File | Purpose |
|---|---|
| `chat.py` | The chatbot |
| `LLM Chat.command` | Starts the chatbot when double-clicked |
| `LLM Chat.app` | The same, as an app with its own icon; made by `build_app.sh` |
| `build_app.sh` | Builds and signs the app |
| `logo.png` | The app's icon |
| `requirements.txt` | Package versions for recreating `llm_chat_env` |
| `notebook.ipynb` | A demo of running the same model from Python |
| `input1.jpg` | Sample image |
