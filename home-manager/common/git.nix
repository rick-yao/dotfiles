{lib, ...}: {
  # `programs.git` writes ~/.config/git/config; remove legacy ~/.gitconfig so it does not shadow it.
  # https://git-scm.com/docs/git-config#Documentation/git-config.txt---global
  home.activation.removeExistingGitconfig = lib.hm.dag.entryBefore ["checkLinkTargets"] ''
    rm -f ~/.gitconfig
  '';

  programs.git = {
    enable = true;
    settings = {
      user = {
        name = "Rick Yao";
        email = "abneryaoo@gmail.com";
      };
      core.editor = "nvim";
      push.default = "current";
      push.autoSetupRemote = true;
      init.defaultBranch = "main";
    };

    ignores = [
      ".DS_Store"
    ];

    includes = [
      {
        # Use a different email & name under ~/work/
        path = "~/work/.gitconfig";
        condition = "gitdir:~/work/";
      }
    ];
  };
}
