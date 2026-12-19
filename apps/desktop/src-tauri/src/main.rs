#![cfg_attr(windows, windows_subsystem = "windows")]

#[cfg(windows)]
mod windows;

#[cfg(windows)]
fn main() {
    windows::start();
}

#[cfg(not(windows))]
fn main() {
    eprintln!("Kenrori Localize cần Windows x64 cho bản thử desktop.");
}
