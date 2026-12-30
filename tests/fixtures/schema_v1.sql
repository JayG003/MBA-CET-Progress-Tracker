CREATE TABLE institutes (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
                    CHECK(normalize_institute_name(name) <> ''),
                created_at TEXT NOT NULL
            );

CREATE TABLE mock_tests (
                id INTEGER PRIMARY KEY,

                mock_name TEXT NOT NULL
                    CHECK(trim(mock_name) <> ''),

                institute_id INTEGER NOT NULL
                    REFERENCES institutes(id) ON DELETE RESTRICT,

                test_date TEXT NOT NULL,

                difficulty TEXT NOT NULL
                    CHECK(difficulty IN ('Easy', 'Medium', 'Hard')),

                pattern_id TEXT NOT NULL
                    CHECK(pattern_id = 'pattern2027'),

                lr_marks INTEGER NOT NULL CHECK(typeof(lr_marks) = 'integer' AND lr_marks BETWEEN 0 AND 60),
ar_marks INTEGER NOT NULL CHECK(typeof(ar_marks) = 'integer' AND ar_marks BETWEEN 0 AND 10),
qa_marks INTEGER NOT NULL CHECK(typeof(qa_marks) = 'integer' AND qa_marks BETWEEN 0 AND 40),
varc_marks INTEGER NOT NULL CHECK(typeof(varc_marks) = 'integer' AND varc_marks BETWEEN 0 AND 40),

                notes TEXT NOT NULL DEFAULT '',

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

CREATE TABLE goals (
                id INTEGER PRIMARY KEY,

                pattern_id TEXT NOT NULL
                    CHECK(pattern_id = 'pattern2027'),

                lr_target INTEGER NOT NULL CHECK(typeof(lr_target) = 'integer' AND lr_target BETWEEN 0 AND 60),
ar_target INTEGER NOT NULL CHECK(typeof(ar_target) = 'integer' AND ar_target BETWEEN 0 AND 10),
qa_target INTEGER NOT NULL CHECK(typeof(qa_target) = 'integer' AND qa_target BETWEEN 0 AND 40),
varc_target INTEGER NOT NULL CHECK(typeof(varc_target) = 'integer' AND varc_target BETWEEN 0 AND 40),

                effective_at TEXT NOT NULL
            );

CREATE UNIQUE INDEX idx_institutes_name
            ON institutes(normalize_institute_name(name));

CREATE INDEX idx_mock_tests_date
            ON mock_tests(test_date, id);

CREATE INDEX idx_mock_tests_institute
            ON mock_tests(institute_id);

CREATE INDEX idx_goals_current
            ON goals(pattern_id, effective_at, id);

PRAGMA user_version = 1;
