{
  lib,
  pkgs,
  ...
}: let
  rustToolchain = pkgs.rust-bin.stable.latest.default.override {
    extensions = [
      "rust-src"
      "rust-analyzer"
    ];
  };
  shuckSources = lib.importJSON ../packages/shuck-sources.json;
  shuckPkg =
    if shuckSources.sources ? ${pkgs.stdenv.hostPlatform.system}
    then pkgs.callPackage ../packages/shuck.nix {}
    else null;
in {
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

  home.packages =
    (with pkgs; [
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
      pkg-config
      poppler
      protobuf
      rustToolchain
      zellij
    ])
    ++ lib.optional (shuckPkg != null) shuckPkg;

  home.file.".cargo/config.toml".text = ''
    [source.crates-io]
    replace-with = "rsproxy-sparse"

    [source.rsproxy-sparse]
    registry = "sparse+https://rsproxy.cn/index/"

    [net]
    git-fetch-with-cli = true
  '';

  programs.zsh.envExtra = ''
    export PATH="$PATH:$HOME/.cargo/bin"
  '';
}
