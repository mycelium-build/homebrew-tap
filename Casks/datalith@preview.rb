cask "datalith@preview" do
  version "1.1.0-rc.2"
  sha256 "6b32baaf838ed42f6f1eb6f355ad609be925fe1432278ad551f8af2cb4507f84"

  url "https://github.com/mycelium-build/datalith-app/releases/download/v#{version}/Datalith.Preview_#{version}_aarch64.dmg"
  name "Datalith Preview"
  desc "Local-first knowledge workspace"
  homepage "https://datalith.work/"

  livecheck do
    url "https://updates.datalith.work/preview"
    strategy :json do |json|
      json["version"] if json["version"] != "0.0.0"
    end
  end

  auto_updates true
  depends_on arch: :arm64
  depends_on :macos

  app "Datalith Preview.app"

  uninstall quit: "build.mycelium.datalith-preview"
end
