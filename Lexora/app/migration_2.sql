CREATE TABLE daily_focus(id INTEGER PRIMARY KEY CHECK(id=1), word INTEGER NOT NULL REFERENCES words ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS reviews_success ON reviews(word,undone,rating);
