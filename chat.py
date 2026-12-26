"""Chat in the terminal with Huihui-Qwen3.5-4B-abliterated, running locally from a GGUF.

    conda activate llm_chat_env
    python chat.py
    python chat.py --thinking on --temperature 0.6 --system "Answer briefly."

Type /help in the chat for commands.
"""

import argparse
import base64
import io
import math
import random
import shlex
import sys
from collections import namedtuple
from pathlib import Path

try:
    import readline  # gives input() line editing and history
except ImportError:
    pass
else:
    # Treat pasted text as one input, line breaks included. Python turns this off by
    # default, and it needs GNU Readline: libedit, used by some Pythons, lacks it.
    if "libedit" not in (readline.__doc__ or ""):
        readline.parse_and_bind("set enable-bracketed-paste on")

REPO_ID = "mradermacher/Huihui-Qwen3.5-4B-abliterated-GGUF"

HELP = """\
Type a message and press Enter. Ctrl-C stops a reply.
Pasted text can span several lines; it isn't sent until you press Enter.

  /image PATH [PATH ...]  attach images to your next message (you can drag files in)
  /image clear            remove images you attached but haven't sent
  /system TEXT            set the system prompt (/system clear removes it)
  /settings               show the model settings
  /SETTING VALUE          change a setting, e.g. /thinking on, /max_tokens 2000, /top_k 40
  /SETTING auto           return a setting to its default
  /reset                  forget the conversation (settings are kept)
  /help                   show this help
  /quit                   exit (or Ctrl-D)"""


# ---------------------------------------------------------------- settings

Setting = namedtuple("Setting", "type low high help")

SETTINGS = {
    "thinking": Setting(bool, None, None, "reason before answering (on/off)"),
    "max_tokens": Setting(int, 1, None, "longest reply, including any thinking"),
    "temperature": Setting(float, 0, None, "randomness; 0 always picks the likeliest token"),
    "top_p": Setting(float, 0, 1, "sample from the likeliest tokens totalling this probability"),
    "top_k": Setting(int, 0, None, "sample from this many of the likeliest tokens (0 = no limit)"),
    "min_p": Setting(float, 0, 1, "drop tokens below this fraction of the likeliest one"),
    "presence_penalty": Setting(float, -2, 2, "discourage tokens that have already appeared"),
    "repeat_penalty": Setting(float, 0.01, None, "penalise repeated tokens (1 = off)"),
    "seed": Setting(int, 0, 2**32 - 1, "fix this for repeatable replies"),
    "max_image_side": Setting(int, 32, None, "shrink attached images to this many pixels"),
}

# Sampling values are the ones Qwen recommends for each mode
DEFAULTS = {
    "thinking": False,
    "top_k": 20,
    "min_p": 0.0,
    "presence_penalty": 1.5,
    "repeat_penalty": 1.0,
    "seed": None,  # a new random seed for every reply
    "max_image_side": 1024,
}
MODE_DEFAULTS = {
    False: {"max_tokens": 1024, "temperature": 0.7, "top_p": 0.8},
    True: {"max_tokens": 4096, "temperature": 1.0, "top_p": 0.95},
}


def parse_setting(name, text):
    """Convert text to a valid value for the setting, or raise ValueError."""
    setting = SETTINGS[name]
    if setting.type is bool:
        choices = {"on": True, "true": True, "off": False, "false": False}
        if text.lower() not in choices:
            raise ValueError(f"{name} must be on or off")
        return choices[text.lower()]

    kind = "a whole number" if setting.type is int else "a number"
    try:
        value = setting.type(text)
    except ValueError:
        raise ValueError(f"{name} must be {kind}") from None
    if not math.isfinite(value):
        raise ValueError(f"{name} must be {kind}")
    if setting.low is not None and value < setting.low:
        raise ValueError(f"{name} must be at least {setting.low}")
    if setting.high is not None and value > setting.high:
        raise ValueError(f"{name} must be at most {setting.high}")
    return value


COMMANDS = {"image", "system", "settings", "reset", "help", "quit", "exit", *SETTINGS}


def split_command(text):
    """Split "/name argument" into a normalised name and its argument."""
    name, *rest = text.strip()[1:].split(None, 1) or [""]
    return name.lower().replace("-", "_"), rest[0] if rest else ""


def is_command(text):
    """Pasted multi-line text can start with "/" (e.g. "// a comment") without being a command."""
    if not text.lstrip().startswith("/"):
        return False
    return "\n" not in text or split_command(text)[0] in COMMANDS


# ---------------------------------------------------------------- images

ImageInput = namedtuple("ImageInput", "name uri tokens")


def load_image(path, max_side):
    from PIL import Image, ImageOps

    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    # The model uses one token per 32x32 pixel patch, plus start and end markers
    tokens = math.ceil(img.width / 32) * math.ceil(img.height / 32) + 2
    return ImageInput(Path(path).name, uri, tokens)


def split_paths(text):
    """Split typed or dragged-in paths, allowing quotes, escapes and one unquoted path with spaces."""
    if Path(text).expanduser().is_file():
        return [text]
    try:
        return shlex.split(text)
    except ValueError:  # unbalanced quote, e.g. an apostrophe in a file name
        return [text]


# ---------------------------------------------------------------- chat


class Chat:
    def __init__(self, quant, context, overrides, system):
        from huggingface_hub import hf_hub_download
        from llama_cpp import Llama, mtmd_cpp
        from llama_cpp._logger import llama_log_callback
        from llama_cpp.llama_chat_format import MTMDChatHandler

        def download(name):
            # Public repo, so skip the saved login: an expired one would cause a 401
            return hf_hub_download(REPO_ID, f"Huihui-Qwen3.5-4B-abliterated.{name}.gguf", token=False)

        self.llm = Llama(model_path=download(quant), n_gpu_layers=-1, n_ctx=context, verbose=False)
        # The vision code ignores verbose=False; this hides its debug output but keeps errors
        mtmd_cpp.mtmd_helper_log_set(llama_log_callback, None)
        self.handler = MTMDChatHandler(clip_model_path=download("mmproj-f16"), verbose=False)

        self.overrides = overrides  # only the settings the user has changed
        self.system = system
        self.turns = []  # (text, images, answer)
        self.pending = []  # images for the next message

    def settings(self):
        thinking = self.overrides.get("thinking", DEFAULTS["thinking"])
        return {**DEFAULTS, **MODE_DEFAULTS[thinking], **self.overrides}

    # ---- commands

    def command(self, line):
        """Run a slash command. Returns False when the user wants to quit."""
        name, arg = split_command(line)

        if name in ("quit", "exit"):
            return False
        if name == "help":
            print(HELP)
        elif name == "settings":
            self.show_settings()
        elif name == "reset":
            self.turns, self.pending = [], []
            print("Conversation cleared.")
        elif name == "system":
            if arg:
                self.system = None if arg.lower() == "clear" else arg
            print(f"System prompt: {self.system or '(none)'}")
        elif name == "image":
            self.attach(arg)
        elif name in SETTINGS:
            self.change_setting(name, arg)
        else:
            print(f"Unknown command /{name}. Type /help for the list.")
        return True

    def show_settings(self):
        values = self.settings()
        for name, setting in SETTINGS.items():
            shown = self.format_value(values[name]) + ("" if name in self.overrides else " (auto)")
            print(f"  {name:<17} {shown:<14} {setting.help}")

    @staticmethod
    def format_value(value):
        return {None: "random", True: "on", False: "off"}[value] if value is None or isinstance(value, bool) else str(value)

    def change_setting(self, name, arg):
        if arg.lower() == "auto":
            self.overrides.pop(name, None)
        elif arg:
            try:
                self.overrides[name] = parse_setting(name, arg)
            except ValueError as error:
                print(f"{error}.")
                return
        print(f"{name} = {self.format_value(self.settings()[name])}")

    def attach(self, arg):
        if arg.lower() == "clear":
            self.pending = []
        elif arg:
            for path in split_paths(arg):
                try:
                    self.pending.append(load_image(Path(path).expanduser(), self.settings()["max_image_side"]))
                except Exception as error:  # Pillow raises many types for bad files
                    print(f"Couldn't load {path}: {error}")
        names = ", ".join(image.name for image in self.pending)
        print(f"Attached to your next message: {names or '(nothing)'}")

    # ---- replies

    def count_tokens(self, text, images=()):
        # The extra 16 covers the chat template's markers around each message
        return len(self.llm.tokenize(text.encode(), add_bos=False)) + 16 + sum(i.tokens for i in images)

    def fit_context(self, text, images, max_tokens):
        """Drop the oldest turns until the reply fits. Returns the reply's token limit."""
        fixed = self.count_tokens(self.system or "") + self.count_tokens(text, images)
        room = self.llm.n_ctx() - fixed
        if room < 1:
            raise ValueError("That message is too long for the context window. Shorten it, or restart with a larger --context")

        sizes = [self.count_tokens(t, i) + self.count_tokens(a) for t, i, a in self.turns]
        dropped = 0
        while dropped < len(sizes) and sum(sizes[dropped:]) + max_tokens > room:
            dropped += 1
        if dropped:
            self.turns = self.turns[dropped:]
            print(f"[Context full: forgot the oldest {dropped} message(s) and their replies]")
        return min(max_tokens, room - sum(sizes[dropped:]))

    def build_messages(self, text, images):
        messages = [{"role": "system", "content": self.system}] if self.system else []
        for user_text, user_images, answer in [*self.turns, (text, images, None)]:
            content = [{"type": "image_url", "image_url": {"url": image.uri}} for image in user_images]
            content.append({"type": "text", "text": user_text})
            messages.append({"role": "user", "content": content})
            if answer is not None:
                messages.append({"role": "assistant", "content": answer})
        return messages

    def reply(self, text):
        """Stream a reply to the message and add both to the conversation."""
        images = self.pending
        options = self.settings()
        thinking = options.pop("thinking")
        options.pop("max_image_side")
        options["max_tokens"] = self.fit_context(text, images, options["max_tokens"])
        if options["seed"] is None:
            options["seed"] = random.getrandbits(32)

        dim, normal = ("\033[2m", "\033[0m") if sys.stdout.isatty() else ("", "")
        answer, in_thought, finish = "", thinking, None
        print(f"\n{dim}[thinking]" if thinking else "", flush=True)
        try:
            for chunk in self.handler(
                llama=self.llm,
                messages=self.build_messages(text, images),
                enable_thinking=thinking,
                stop=["<|im_end|>"],
                stream=True,
                **options,
            ):
                choice = chunk["choices"][0]
                finish = choice["finish_reason"] or finish
                piece = choice["delta"].get("content") or ""
                if in_thought:
                    # </think> is a single token, so it always arrives in one piece
                    thought, end, piece = piece.partition("</think>")
                    print(thought, end="", flush=True)
                    if not end:
                        continue
                    in_thought = False
                    print(f"{normal}[answer]")
                if not answer:
                    piece = piece.lstrip()
                answer += piece
                print(piece, end="", flush=True)
        except KeyboardInterrupt:
            finish = "stopped"
        finally:
            print(normal)

        if finish == "length":
            print("[Reply cut off: it reached the token limit. Raise it with /max_tokens]")
        elif finish == "stopped":
            print("[Stopped]")
        if answer.strip():
            self.turns.append((text, images, answer.strip()))
            self.pending = []
        else:
            print("[No answer, so that message wasn't added to the conversation]")
        print()


def parse_args():
    parser = argparse.ArgumentParser(description="Chat with Huihui-Qwen3.5-4B-abliterated in the terminal.")
    parser.add_argument("--system", help="system prompt")
    parser.add_argument("--quant", default="Q4_K_M", help="GGUF quantization to use, e.g. Q8_0 (default: %(default)s)")
    parser.add_argument("--context", type=int, default=16384, help="context window in tokens (default: %(default)s)")
    group = parser.add_argument_group("model settings (can also be changed in the chat)")
    for name, setting in SETTINGS.items():
        group.add_argument("--" + name.replace("_", "-"), metavar="VALUE", help=setting.help)
    args = parser.parse_args()

    overrides = {}
    for name in SETTINGS:
        if getattr(args, name) is not None:
            try:
                overrides[name] = parse_setting(name, getattr(args, name))
            except ValueError as error:
                parser.error(str(error))
    return args, overrides


def main():
    args, overrides = parse_args()
    print("Loading the model (the first run downloads about 3.4 GB)...", flush=True)
    chat = Chat(args.quant, args.context, overrides, args.system)
    print("Ready. Type a message, or /help for commands.\n")
    try:
        run(chat)
    finally:
        chat.llm.close()  # llama.cpp crashes at exit if the model is still loaded


def run(chat):
    while True:
        try:
            # Keep the first line's indentation, which matters in pasted code
            line = input("You> ").rstrip().lstrip("\n")
        except KeyboardInterrupt:
            print("\n(Type /quit or press Ctrl-D to exit)")
            continue
        except EOFError:
            print()
            break
        if not line:
            continue
        if is_command(line):
            if not chat.command(line):
                break
            continue
        try:
            chat.reply(line)
        except (ValueError, RuntimeError) as error:
            print(f"Error: {error}\n")


if __name__ == "__main__":
    main()
