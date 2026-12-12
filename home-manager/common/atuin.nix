{
  config,
  lib,
  pkgs,
  ...
}: let
  # Pre-compile Atuin's Zsh init script at build time and replace `$(atuin uuid)` with
  # pure-Zsh UUIDv7 generation to avoid spawning an extra process on every shell startup.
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
  programs.atuin = {
    enable = true;
    enableZshIntegration = false;
    flags = ["--disable-up-arrow"];
  };

  programs.zsh.initContent = lib.mkIf config.programs.atuin.enable ''
    if [[ $options[zle] = on ]]; then
      source ${atuinZshInit}
    fi
  '';
}
