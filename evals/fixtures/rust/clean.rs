use std::fs;
use std::io;
use std::path::Path;

pub fn read_names(path: &Path) -> io::Result<Vec<String>> {
    let text = fs::read_to_string(path)?;
    Ok(text.lines().map(str::to_owned).collect())
}
