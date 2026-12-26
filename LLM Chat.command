#!/bin/bash
# Double-click to start the chatbot in a Terminal window.
# Keep this file in the same folder as chat.py; to launch it from elsewhere, make an alias.

PYTHON="$HOME/opt/anaconda3/envs/llm_chat_env/bin/python"

cd "$(dirname "$0")" || exit 1
clear

if [ ! -x "$PYTHON" ]; then
    echo "Couldn't find the llm_chat_env environment at:"
    echo "  $PYTHON"
    status=1
else
    "$PYTHON" chat.py "$@"
    status=$?
fi

# Keep the window open after a failure so the error can be read
if [ "$status" -ne 0 ]; then
    echo
    read -r -p "The chatbot stopped with an error. Press Enter to close."
fi
exit "$status"
