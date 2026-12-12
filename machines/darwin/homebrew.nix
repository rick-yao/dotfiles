{
  inputs,
  user,
  ...
}: {
  imports = [
    inputs.nix-homebrew.darwinModules.nix-homebrew
  ];

  nix-homebrew = {
    enable = true;
    enableRosetta = false;
    enableZshIntegration = false;
    inherit user;
  };

  homebrew = {
    enable = true;

    onActivation = {
      autoUpdate = true;
      # 'zap': uninstalls all formulae (and related files) not listed here.
      cleanup = "zap";
    };

    taps = [
      "1password/tap"
      "koekeishiya/formulae"
      "oven-sh/bun"
      "buo/cask-upgrade"
      "tw93/tap"
      "farion1231/ccswitch"
      "docker/tap"
    ];

    brews = [
      "pnpm"
      "telnet"
      "cocoapods"
      "fastlane"
      "yarn"
      "mas"
      "gnu-sed"
      "luarocks"
      "bun"
      "python"
      "uv"
      "cloudflared"
      "mole"
      "swiftformat"
      "xcodegen"
      "herdr"
    ];

    casks = [
      "firefox"
      "1password-cli"
      "google-chrome"
      "google-chrome@dev"
      "visual-studio-code"
      "kitty"
      "amethyst"
      "syntax-highlight"
      "alacritty"
      "font-symbols-only-nerd-font"
      "appcleaner"
      "coteditor"
      "cyberduck"
      "fork"
      "input-source-pro"
      "keka"
      "mos"
      "spotify"
      "snipaste"
      "font-monaspace"
      "font-jetbrains-mono"
      "font-jetbrains-mono-nerd-font"
      "font-fira-code"
      "microsoft-edge"
      "macupdater"
      "zed"
      "font-cascadia-code"
      "stats"
      "raycast"
      "skim"
      "loop"
      "proxy-audio-device"
      "ghostty"
      "tailscale-app"
      "cursor"
      "copilot-cli"
      "claude-code"
      "claude"
      "cc-switch"
      "codex"
      "antigravity-cli"
    ];
  };
}
