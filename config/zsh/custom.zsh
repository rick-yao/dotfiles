#!/bin/zsh
# Hot-editable Zsh aliases and helper functions (symlinked into ~/.config/zsh/custom.zsh).

# Case-insensitive tab completion (e.g. cd XXX matches "xxx")
zstyle ':completion:*' matcher-list 'm:{a-z}={A-Z}'

if [[ "$OSTYPE" == "darwin"* ]]; then
    if [[ -d /Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk ]]; then
        SDKROOT="/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
    elif [[ -d /Library/Developer/CommandLineTools/SDKs/MacOSX.sdk ]]; then
        SDKROOT="/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk"
    else
        SDKROOT=$(xcrun --show-sdk-path --sdk macosx)
    fi
    export XCODE_DEVELOPMENT_TEAM="8ZJBHVV6S7"
fi

git_current_branch() {
	git -C "${1:-.}" branch | sed '/^\*/!d;s/\* //'
}

# git alias
alias ga='git add'
alias gck='git switch'
alias gwa='git worktree add'
alias gwr='git worktree remove'
alias gwl='git worktree list'
alias gcl='git clone --recurse-submodules'
alias gc='git commit --verbose'
alias gc!='git commit --verbose --amend'
alias gstall='git stash --all'
alias gstp='git stash pop'
alias gst='git status'
alias gpr='git pull --rebase'
alias gsi='git submodule init'
alias gsu="git submodule update --remote"
alias gft="git difftool --no-symlinks --dir-diff"
alias glg="git log --graph --abbrev-commit --decorate --date=relative --format=format:'%C(bold blue)%h%C(reset) - %C(bold green)(%ar)%C(reset) %C(white)%s%C(reset) %C(dim white)- %an%C(reset)%C(bold yellow)%d%C(reset)' --all"
alias ggpush='git push origin "$(git_current_branch)"'

alias cd="z"
alias ll="eza -laag --git-repos-no-status --classify=always --group-directories-first --time-style=long-iso --git"
alias lls="eza -laag --git-repos-no-status --classify=always --group-directories-first --time-style=long-iso -s=size --git"
alias icat="kitty +kitten icat"
alias nm="~/.config/my_scripts/setup_nvim_security.py"
(( EUID != 0 && $+commands[nvim] )) && [[ "${EDITOR:-}" != "vim" ]] && alias vim="nvim"
alias tma="tmux a"
alias tml="tmux ls"
alias tmk="tmux kill-server"
alias lg="lazygit"
alias pm="pnpm"
alias achrome="open -n /Applications/Google\ Chrome\ Dev.app/ --args --disable-web-security --user-data-dir=$HOME/Downloads/chromeDevData"
alias showFiles="defaults write com.apple.finder AppleShowAllFiles -boolean true ; killall Finder"
alias hideFiles="defaults write com.apple.finder AppleShowAllFiles -boolean false ; killall Finder"
alias brewcl="brew cleanup -s --prune=all"
alias brewup="brew upgrade; brewcl"
alias fly="env https_proxy=http://127.0.0.1:7890 http_proxy=http://127.0.0.1:7890 all_proxy=socks5://127.0.0.1:7890"
alias fle="export https_proxy=http://127.0.0.1:7890 http_proxy=http://127.0.0.1:7890 all_proxy=socks5://127.0.0.1:7890"
alias cnpm="npm --registry=https://registry.npmmirror.com --cache=$HOME/.npm/.cache/cnpm --disturl=https://npmmirror.com/mirrors/node --userconfig=$HOME/.cnpmrc"
alias s="kitty +kitten ssh"
alias compose-update="docker compose down && docker compose pull && docker compose up -d"
alias compose-update-sudo="sudo docker compose down && sudo docker compose pull && sudo docker compose up -d"
alias uuid='python -m uuid'

alias python="python3"
alias dud="dust -D -d 1"
# --- agy aliases ---
alias agy="agy --dangerously-skip-permissions"
alias agyu="agy usage"
alias agyv="agy agentview"
alias agyl="agy conversations list"
alias agyc="agy -c"

print -r -- ' _________________
< Welcome, Human. >
 -----------------
        \   ^__^
         \  (oo)\_______
            (__)\       )\/\
                ||----w |
                ||     ||'

unalias neovim-restore sdot 2>/dev/null

function neovim-restore() {
    local lock_file="${XDG_CONFIG_HOME:-$HOME/.config}/nvim/lazy-lock.json"
    if [[ ! -f "$lock_file" ]]; then
        echo "Error: $lock_file not found." >&2
        return 1
    fi

    local lock_backup
    lock_backup="$(mktemp -t lazy-lock.XXXXXX)" || return 1
    cp "$lock_file" "$lock_backup" || { rm -f "$lock_backup"; return 1; }

    local rc=0
    {
        # Reload pristine lazy-lock.json after startup (in case install_missing() rewrote it),
        # disable lock.update(), then clean removed plugins, install missing ones, and restore all commits.
        LAZY_LOCK_BACKUP="$lock_backup" nvim --headless \
            -c 'lua local lock = require("lazy.manage.lock"); local f = assert(io.open(vim.env.LAZY_LOCK_BACKUP, "r")); lock.lock = vim.json.decode(f:read("*a")); f:close(); lock._loaded = true; lock.update = function() end; local lazy = require("lazy"); lazy.clean({ wait = true, show = false }); lazy.install({ wait = true, show = false, lockfile = true }); lazy.restore({ wait = true, show = false })' \
            +qa
        rc=$?
    } always {
        cp "$lock_backup" "$lock_file"
        rm -f "$lock_backup"
    }
    return $rc
}

function sdot() {
    local dotdir=""
    if (( $+commands[chezmoi] )); then
        dotdir="$(chezmoi source-path 2>/dev/null)"
        [[ -n "$dotdir" ]] && dotdir="$(git -C "$dotdir" rev-parse --show-toplevel 2>/dev/null || echo "$dotdir")"
    fi
    if [[ -z "$dotdir" ]]; then
        local top
        if top="$(git rev-parse --show-toplevel 2>/dev/null)" && [[ -f "$top/config/nvim/lazy-lock.json" ]]; then
            dotdir="$top"
        else
            dotdir="$HOME/dotfiles"
        fi
    fi

    git -C "$dotdir" pull --rebase \
        && git -C "$dotdir" submodule update --init --recursive \
        && { ! (( $+commands[chezmoi] )) || chezmoi apply --progress=false; } \
        && { ! (( $+commands[nvim] )) || [[ ! -f "${XDG_CONFIG_HOME:-$HOME/.config}/nvim/lazy-lock.json" ]] || neovim-restore; }
}

function performace_test() {
	hyperfine --runs 10 'zsh -i -c exit'
}

function convert_to_hevc() {
  local input_filename=$1

  if [[ -z "$input_filename" ]]; then
    echo "Usage: convert_to_hevc <input_filename>"
    return 1
  fi

  local output_filename="hevc_${input_filename}"
  ffmpeg -i "$input_filename" -c:v hevc_videotoolbox -crf 28 "$output_filename"

  echo "Output generated: $output_filename"
}

function f() {
	local tmp="$(mktemp -t "yazi-cwd.XXXXXX")" cwd
	yazi "$@" --cwd-file="$tmp"
	if cwd="$(command cat -- "$tmp")" && [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then
		builtin cd -- "$cwd"
	fi
	rm -f -- "$tmp"
}

gw() {
    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        echo "Error: Not inside a git repository." >&2
        return 1
    fi

    if [ -z "$1" ]; then
        echo "Usage: gw <worktree-branch-name>"
        echo "Type 'gw [TAB]' for a list of worktrees." >&2
        return 1
    fi

    local target_branch="[$1]"
    local target_dir

    target_dir=$(git worktree list | awk -v branch="$target_branch" '$NF == branch {print $1}')

    if [ -z "$target_dir" ]; then
        echo "Error: Worktree for branch '$1' not found." >&2
        echo "Available worktrees:"
        git worktree list >&2
        return 1
    fi

    echo "Jumping to $target_dir"
    cd "$target_dir"
}

_gw() {
    local -a branches

    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        return 1
    fi

    branches=($(git worktree list | awk '{gsub(/[\[\]]/, "", $NF); print $NF}'))

    _describe 'worktree branches' branches
}

compdef _gw gw

_gwr() {
    local -a branches
    local main_worktree_path

    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        return 1
    fi

    main_worktree_path=$(git rev-parse --show-toplevel)

    branches=($(git worktree list | \
        awk -v main_path="$main_worktree_path" \
            '$1 != main_path {gsub(/[\[\]]/, "", $NF); print $NF}'))

    _describe 'removable worktree branches' branches
}

compdef _gwr gwr
