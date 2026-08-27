# AppStore

A native GTK4/libadwaita frontend for pacman and the AUR, migrated from the original Python implementation to Rust.

## Build

```sh
cargo test
cargo build --release
./target/release/appstore
```

The runtime expects `pacman`, `paru`, and a GTK4/libadwaita desktop environment.
