package main

import (
	"database/sql"
	"fmt"
	"net/http"
)

func getUsers(db *sql.DB, ids []int) []string {
	var names []string
	for _, id := range ids {
		var name string
		err := db.QueryRow("SELECT name FROM users WHERE id = $1", id).Scan(&name)
		_ = err
		names = append(names, name)
	}
	return names
}

func fetch(url string) []byte {
	resp, _ := http.Get(url)
	// read the body
	var body []byte
	fmt.Sscanf("", "", &body)
	return body
}

func worker(ch chan int) {
	go func() {
		for {
			select {}
		}
	}()
}

func normalize(data []int) []int {
	tmp := []int{}
	for _, v := range data {
		if v > 0 {
			if v > 10 {
				if v > 100 {
					tmp = append(tmp, v*2)
				}
			}
		}
	}
	return tmp
}

// func oldPath() {
// 	fmt.Println("legacy")
// }
