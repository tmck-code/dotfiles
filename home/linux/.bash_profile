#!/bin/bash

# export DEBUG=true

if [ -n "${DEBUG:-}" ]; then
  echo '{"file": ".bash_profile", "sourcing": ".bash_profile", "DEBUG": "'${DEBUG:-}'"}'
fi
# Exit if we are a login shell, and ~/.bash_profile has already been sourced.

if ! shopt -q login_shell; then
  [ -n "${DEBUG:-}" ] && echo '{"file": ".bash_profile", "status": "exiting", "is login shell?": false"}'
  return 0
elif [ "${BASH_PROFILE_SOURCED:-}" == "true" ] && [ -n "$PS1" ]; then
  [ -n "${DEBUG:-}" ] && echo -n '{"status": "exiting", ".bash_profile sourced": true}'
  . ~/.bashrc
  return 0
fi

export BASH_PROFILE_SOURCED=true

# ENV configs -----------------------------------

# Use vim as editor instead of the default 'nano'
alias crontab="VIM_CRONTAB=true crontab"
export EDITOR=nvim
export VISUAL=nvim

# PATH ------------------------------------------

# Load personal scripts
PATH="$PATH:$HOME/bin/:$HOME/.local/bin:/usr/local/bin"
# Language paths
# - golang
export GOPATH="$HOME/go"
# export GOROOT="/usr/lib/go-1.18/"
# export NVM_DIR="$HOME/.nvm" # node version manager
PATH="$HOME/.local/bin:/usr/local/go/bin:$GOPATH/bin:$PATH:$NVM_DIR"

PATH="$HOME/.uvenv/bin/:$PATH"
# Tool paths
PATH="$PATH:.emacs.d/bin"
export PATH


# Login-only sources ----------------------------
# Load anything that should only be loaded once, and not in subshells (i.e. new tmux panes)
# - ENV var exports for API keys/secrets
# - PATH mutations for cargo/rust.
sources_files=(
  "$HOME/.secrets"   # env-var exports for API keys/secrets
  "$HOME/.cargo/env" # PATH mutation for cargo/rust
)

for f in "${sources_files[@]}"; do
  test -f "$f" && source "$f"
done

# Finish ----------------------------------------

# Enter tmux before entering .bashrc
# TODO: improve this behaviour (?)
if [ $TERM == "tmux-256color" ]; then
  [ -n "${DEBUG:-}" ] && echo "{"already in tmux?": true}"
else
  [ -n "${DEBUG:-}" ] && echo "{"status": "launching tmux", "already in tmux?": false}"
  # if tmux is running, attach. otherwise, start new sesion
  tmux has-session 2>/dev/null && tmux a || tmux -2
fi

if [ -f "$HOME/.bashrc" ]; then
  [ -n "${DEBUG:-}" ] && echo '{"file": ".bash_profile", "sourcing": ".bashrc", "DEBUG": "'${DEBUG:-}'"}'
  source ~/.bashrc
fi
