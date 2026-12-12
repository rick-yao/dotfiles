{
  config,
  lib,
  pkgs,
  ...
}: let
  # Pre-compile Zoxide's Zsh init script at build time for faster shell startup.
  zoxideZshInit = pkgs.runCommand "zoxide-init.zsh" {} ''
    ${lib.getExe pkgs.zoxide} init zsh > "$out"
  '';
in {
  programs.zsh = {
    enable = true;
    enableCompletion = true;
    # Cache compinit dump for 24h (invalidated automatically when .zshrc changes).
    completionInit = ''
      autoload -Uz compinit
      zmodload zsh/datetime 2>/dev/null
      zmodload -F zsh/stat b:zstat 2>/dev/null
      _zcompdump="''${ZDOTDIR:-$HOME}/.zcompdump-$ZSH_VERSION"
      _zcompdump_fresh=0
      if [[ -f "$_zcompdump" ]] && zstat -A _zcd_mtime +mtime "$_zcompdump" 2>/dev/null; then
        zstat -L -A _zrc_mtime +mtime "''${ZDOTDIR:-$HOME}/.zshrc" 2>/dev/null
        if (( EPOCHSECONDS - _zcd_mtime[1] < 86400 && _zcd_mtime[1] >= ''${_zrc_mtime[1]:-0} )); then
          _zcompdump_fresh=1
        fi
      fi
      if (( _zcompdump_fresh )); then
        compinit -C -d "$_zcompdump"
      else
        compinit -d "$_zcompdump"
      fi
      unset _zcompdump _zcompdump_fresh _zcd_mtime _zrc_mtime
    '';
    autosuggestion.enable = true;
    syntaxHighlighting.enable = true;
    historySubstringSearch.enable = true;
    dotDir = "${config.xdg.configHome}/zsh-nix";
    history = {
      path = "$HOME/.config/zsh-nix/.zsh_history";
      save = 10000;
      size = 10000;
    };

    initContent = ''
      source $HOME/.config/zsh/zshrc-nix
      source ${zoxideZshInit}

      # Lazy-load fnm: expose the default node bin immediately without forking `fnm env`,
      # and initialize full multishell switching on first `fnm` invocation or Node project `cd`.
      export FNM_DIR="''${XDG_DATA_HOME:-$HOME/.local/share}/fnm"
      export FNM_VERSION_FILE_STRATEGY="local"
      export FNM_LOGLEVEL="info"
      export FNM_NODE_DIST_MIRROR="https://nodejs.org/dist"
      export FNM_COREPACK_ENABLED="false"
      export FNM_RESOLVE_ENGINES="true"
      if [[ -d "$FNM_DIR/aliases/default/bin" ]]; then
        path=("$FNM_DIR/aliases/default/bin" $path)
      fi
      if (( $+commands[fnm] )); then
        _fnm_lazy_init() {
          unfunction fnm _fnm_lazy_init 2>/dev/null
          eval "$(command fnm env --use-on-cd)"
        }
        fnm() {
          _fnm_lazy_init
          fnm "$@"
        }
        _fnm_autoload_hook() {
          if [[ -f .node-version || -f .nvmrc || -f package.json ]]; then
            _fnm_lazy_init
            fnm use --silent-if-unchanged
          fi
        }
        autoload -Uz add-zsh-hook
        add-zsh-hook chpwd _fnm_autoload_hook
      fi
    '';

    envExtra = ''
      source $HOME/.config/zsh/zshenv-nix
    '';

    plugins = [
      {
        name = "fzf-tab";
        src = "${pkgs.zsh-fzf-tab}/share/fzf-tab";
      }
    ];
  };
}
