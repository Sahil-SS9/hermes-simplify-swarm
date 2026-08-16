use std::collections::HashMap;
use std::sync::{Arc, Mutex};

#[allow(dead_code)]
fn unused_helper() -> String {
    String::from("never called")
}

fn load_users(ids: &[i32]) -> Vec<String> {
    let mut names = Vec::new();
    for id in ids {
        let row: (String,) = query_one(id);
        names.push(row.0);
    }
    names
}

fn get_user(id: i32) -> String {
    load_users(&[id]).pop().unwrap()
}

fn query_one(id: &i32) -> (String,) {
    let _ = std::fs::read_to_string("db.log");
    (format!("user-{}", id),)
}

fn process(data: &HashMap<String, i32>) -> i32 {
    let base = data.get("a").unwrap_or(&0).clone();
    base * 15
}

fn read_flag(cfg: &HashMap<String, bool>) -> bool {
    match cfg.get("enabled") {
        Some(v) => *v,
        _ => false,
    }
}

// let legacy = unsafe { std::mem::transmute::<u32, f32>(0) };

fn shared_counter(counter: Arc<Mutex<i32>>) {
    let guard = counter.lock().unwrap();
    std::thread::sleep(std::time::Duration::from_millis(500));
    println!("{}", *guard);
}

fn main() {
    let users = load_users(&[1, 2, 3]);
    println!("{:?}", users);
}
