{
  lib,
  stdenvNoCC,
  fetchurl,
}: let
  data = lib.importJSON ./shuck-sources.json;
  inherit (stdenvNoCC.hostPlatform) system;
  source =
    data.sources.${system}
    or (throw "shuck: unsupported system ${system}");
in
  stdenvNoCC.mkDerivation {
    pname = "shuck";
    inherit (data) version;

    src = fetchurl {
      url = "https://github.com/ewhauser/shuck/releases/download/v${data.version}/${source.asset}";
      inherit (source) hash;
    };

    dontConfigure = true;
    dontBuild = true;

    installPhase = ''
      runHook preInstall
      install -Dm755 shuck "$out/bin/shuck"
      runHook postInstall
    '';

    meta = {
      description = "A fast shell script linter, formatter, and language server";
      homepage = "https://github.com/ewhauser/shuck";
      changelog = "https://github.com/ewhauser/shuck/blob/main/CHANGELOG.md";
      license = lib.licenses.mit;
      mainProgram = "shuck";
      platforms = builtins.attrNames data.sources;
    };
  }
