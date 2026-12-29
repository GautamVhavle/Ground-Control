// swift-tools-version: 6.0

import PackageDescription

let package = Package(
    name: "GroundControlApplePolish",
    platforms: [.macOS(.v12)],
    products: [.executable(name: "ground-control-apple-polish", targets: ["GroundControlApplePolish"])],
    targets: [
        .executableTarget(
            name: "GroundControlApplePolish",
            linkerSettings: [.linkedFramework("FoundationModels")]
        )
    ]
)
