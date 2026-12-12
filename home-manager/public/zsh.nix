{
  config,
  lib,
  pkgs,
  profile ? "full",
  ...
}: let
  zoxideZshInit = pkgs.runCommand "zoxide-init.zsh" {} ''
    ${lib.getExe pkgs.zoxide} init zsh > "$out"
  '';

  atuinBin = lib.getExe config.programs.atuin.package;
  atuinFlags = lib.escapeShellArgs config.programs.atuin.flags;
  atuinZshInit =
    pkgs.runCommand "atuin-init.zsh"
    {
      nativeBuildInputs = [pkgs.writableTmpDirAsHomeHook];
    }
    ''
      ${atuinBin} init zsh ${atuinFlags} > "$out.raw"
      awk '
        /export ATUIN_SESSION=\$\(atuin uuid\)/ {
          print "    if [[ -n \"''${EPOCHREALTIME-}\" ]]; then"
          print "        _atuin_t=''${EPOCHREALTIME}"
          print "        _atuin_ms=$(( ''${_atuin_t%.*} * 1000 + 10#''${''${_atuin_t#*.}[1,3]} ))"
          print "        printf -v ATUIN_SESSION \"%012x7%03x%04x%04x%04x%04x\" \\"
          print "            $_atuin_ms \\"
          print "            $(( RANDOM & 0xfff )) \\"
          print "            $(( (RANDOM & 0x3fff) | 0x8000 )) \\"
          print "            $(( ((RANDOM << 1) | (RANDOM & 1)) & 0xffff )) \\"
          print "            $(( ((RANDOM << 1) | (RANDOM & 1)) & 0xffff )) \\"
          print "            $(( ((RANDOM << 1) | (RANDOM & 1)) & 0xffff ))"
          print "        export ATUIN_SESSION"
          print "        unset _atuin_t _atuin_ms"
          print "    else"
          print "        export ATUIN_SESSION=$(atuin uuid)"
          print "    fi"
          next
        }
        { print }
      ' "$out.raw" > "$out"
      grep -q 'printf -v ATUIN_SESSION' "$out"
    '';
in {
  programs.zsh = {
    enable = true;
    enableCompletion = true;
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

      if [[ $options[zle] = on ]]; then
        source ${atuinZshInit}
      fi
    '';
    envExtra = ''
      source $HOME/.config/zsh/zshenv-nix
      ${
        if pkgs.stdenv.isLinux && profile != "router"
        then ''
          export LIBVA_DRIVER_NAME="iHD"  # or i965 depending on your GPU
          export LIBVA_DRIVERS_PATH="${pkgs.intel-media-driver}/lib/dri:${pkgs.intel-vaapi-driver}/lib/dri"
        ''
        else ""
      }
    '';

    plugins = [
      {
        name = "fzf-tab";
        src = "${pkgs.zsh-fzf-tab}/share/fzf-tab";
      }
    ];
  };

  programs.atuin = {
    enable = true;
    enableZshIntegration = false;
    flags = ["--disable-up-arrow"];
  };
}
