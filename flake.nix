{
  description = "polymorph: generate coding-harness hook configs from one canonical agent config";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  # the agent log, vendored into vendor/backchannel/ by `just vendor-backchannel`;
  # checks.backchannel-vendored fails when the copy differs from this pin
  inputs.backchannel = {
    url = "github:NireBryce/backchannel";
    flake = false;
  };

  outputs = { self, nixpkgs, backchannel }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAll (pkgs: {
        default = pkgs.python3Packages.buildPythonApplication {
          pname = "polymorph";
          version = "0.0.1.dev1";
          pyproject = true;
          src = ./.;
          build-system = [ pkgs.python3Packages.setuptools ];
          # stdlib only; the suite runs as checks.default instead
          doCheck = false;
          meta = {
            description = "Generate coding-harness hook configs from one canonical agent config";
            license = pkgs.lib.licenses.asl20;
            mainProgram = "polymorph";
          };
        };
      });

      apps = forAll (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.default}/bin/polymorph";
        };
      });

      checks = forAll (pkgs: {
        default = pkgs.runCommand "polymorph-tests"
          { nativeBuildInputs = [ pkgs.python3 pkgs.git ]; } ''
          cp -r ${./.} src-copy
          chmod -R u+w src-copy
          cd src-copy
          PYTHONPATH=src python3 -m unittest discover -s tests
          touch $out
        '';
        # vendor/backchannel/ must be exactly the backchannel commit flake.lock pins
        backchannel-vendored = pkgs.runCommand "backchannel-vendored" { } ''
          stale() { echo "vendor/backchannel/$1 does not match backchannel ${backchannel.rev} (flake.lock); run: just vendor-backchannel" >&2; exit 1; }
          for file in agent_log.py LICENSE; do
            cmp -s ${backchannel}/$file ${./vendor/backchannel}/$file || stale $file
          done
          [ "$(cat ${./vendor/backchannel/REV})" = "${backchannel.rev}" ] || stale REV
          touch $out
        '';
      });
    };
}
