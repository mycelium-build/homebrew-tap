cask "datalith" do
  version "1.1.2"
  sha256 "ec2b1465b7ca1e14864ea50aa7b8329aa2fa3065920b0f76a2f04622e03d540d"

  url "https://github.com/mycelium-build/datalith-app/releases/download/v#{version}/Datalith_#{version}_aarch64.dmg"
  name "Datalith"
  desc "Local-first knowledge workspace"
  homepage "https://datalith.work/"

  livecheck do
    url "https://updates.datalith.work/stable"
    strategy :json do |json|
      json["version"] if json["version"] != "0.0.0"
    end
  end

  auto_updates true
  depends_on arch: :arm64
  depends_on :macos

  app "Datalith.app"

  uninstall quit: "build.mycelium.datalith"
end
