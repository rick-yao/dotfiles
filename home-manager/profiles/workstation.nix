{pkgs, ...}: {
  # Workstation layer shared by macOS and full Linux environments (excluded on router).
  programs.git = {
    signing = {
      key = "~/.ssh/id_ed25519.pub";
      signByDefault = true;
    };
    settings = {
      gpg.format = "ssh";
      url."git@github.com:".insteadOf = "https://github.com/";
    };
  };

  home.packages = with pkgs; [
    _7zz
    alejandra
    asciinema
    axel
    chafa
    cowsay
    deadnix
    deno
    exiftool
    fastfetch
    ffmpeg
    gh
    glow
    gnupg
    go
    hyfetch
    hyperfine
    imagemagick
    lua54Packages.lua
    nixd
    onefetch
    ouch
    poppler
    protobuf
    zellij
  ];
}
