#!/bin/bash
# Double-click to start the chatbot in a Terminal window.
# Keep this file in the same folder as chat.py; to launch it from elsewhere, make an alias.

PYTHON="$HOME/opt/anaconda3/envs/llm_chat_env/bin/python"

HERE="$(cd "$(dirname "$0")" && pwd)" || exit 1
case "$HERE" in
    *.app/Contents/Resources) cd "$HOME" || exit 1 ;;  # started by LLM Chat.app
    *) cd "$HERE" || exit 1 ;;
esac
clear

if [ ! -x "$PYTHON" ]; then
    echo "Couldn't find the llm_chat_env environment at:"
    echo "  $PYTHON"
    status=1
else
    "$PYTHON" "$HERE/chat.py" "$@"
    status=$?
fi

# Keep the window open after a failure so the error can be read
if [ "$status" -ne 0 ]; then
    echo
    read -r -p "The chatbot stopped with an error. Press Enter to close."
fi
exit "$status"
