{
  config,
  lib,
  pkgs,
  ...
}: let
  # Pre-compile Starship's Zsh init script at build time to avoid forking `starship` on every shell startup.
  starshipBin = lib.getExe config.programs.starship.package;
  starshipZshInit = pkgs.runCommand "starship-init.zsh" {} ''
    export TERM=xterm-256color
    export STARSHIP_SHELL=zsh
    export STARSHIP_CONFIG=${../../config/starship/starship.toml}
    ${starshipBin} init zsh --print-full-init | grep -v -- '--continuation' > "$out"
    prompt2="$(${starshipBin} prompt --continuation)"
    sq="'"
    printf "PROMPT2='%s'\n" "''${prompt2//$sq/$sq\\$sq$sq}" >> "$out"
    grep -q '^PROMPT2=' "$out"
  '';
in {
  programs.starship = {
    enable = true;
    enableBashIntegration = true;
    enableZshIntegration = false;
    enableNushellIntegration = true;
  };

  programs.zsh.initContent = lib.mkIf config.programs.starship.enable ''
    if [[ "$TERM" != "dumb" && "$TERM" != "linux" ]]; then
      source ${starshipZshInit}
    fi
  '';
}
