{
  lib,
  pkgs,
  ...
}: {
  imports = [
    ../common
    ./workstation.nix
  ];

  home.packages =
    (with pkgs; [
      _1password-cli
      cmake
      gcc
      libsecret
      ncdu
      pandoc
      pnpm
      python314
      uv
      yarn
    ])
    ++ lib.optionals pkgs.stdenv.hostPlatform.isx86_64 (with pkgs; [
      # Intel VA-API drivers for ffmpeg hardware acceleration (x86_64 only)
      intel-media-driver # iHD
      intel-vaapi-driver # i965
      libva
      libva-utils
    ]);

  programs.zsh.envExtra = lib.optionalString pkgs.stdenv.hostPlatform.isx86_64 ''
    export LIBVA_DRIVER_NAME="iHD"
    export LIBVA_DRIVERS_PATH="${pkgs.intel-media-driver}/lib/dri:${pkgs.intel-vaapi-driver}/lib/dri"
  '';
}
