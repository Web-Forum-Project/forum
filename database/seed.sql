USE forum;
INSERT INTO users (id, first_name, last_name, email, username, password_hash, role, is_blocked, created_at) VALUES
(1, 'Ana',    'Petrova',  'ana@example.com',    'ana_admin', '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'admin', 0, '2026-01-05 09:00:00'),
(2, 'Boris',  'Ivanov',   'boris@example.com',  'boris',     '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'user',  0, '2026-01-10 10:30:00'),
(3, 'Clara',  'Dimitrova','clara@example.com',  'clara',     '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'user',  0, '2026-01-12 14:15:00'),
(4, 'Dimitar','Georgiev', 'dimitar@example.com','dimitar',   '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'user',  0, '2026-02-01 08:45:00'),
(5, 'Elena',  'Koleva',   'elena@example.com',  'elena',     '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'user',  0, '2026-02-14 16:20:00'),
(6, 'Spammy', 'McSpam',   'spam@example.com',   'spammer',   '$2b$12$Q826kAgruCOHqyvcyD2PyuXDI6H48M3d8VhaMvJWhk7cYdBwUemQa', 'user',  1, '2026-03-01 03:00:00');

-- Seed users have no confirmation link, so treat them as already confirmed.
UPDATE users SET email_confirmed = TRUE;

INSERT INTO tags (id, name, status, requested_by) VALUES
(1, 'python',     'approved', 1),
(2, 'sql',        'approved', 1),
(3, 'git',        'approved', 1),
(4, 'fastapi',    'approved', 1),
(5, 'javascript', 'approved', 1),
(6, 'testing',    'approved', 1),
(7, 'beginner',   'approved', 1),
(8, 'docker',     'pending',  3);

INSERT INTO topics (id, author_id, title, content, is_locked, is_private, best_reply_id, created_at) VALUES
(1, 2, 'How do I start learning Python as a total beginner?', 'I have never written code before. Which resources and small projects would you recommend for the first month?', 0, 0, NULL, '2026-03-02 10:00:00'),
(2, 3, 'Difference between INNER JOIN and LEFT JOIN in SQL?', 'I keep mixing up INNER JOIN and LEFT JOIN. Can someone explain with a simple example using two tables?', 0, 0, NULL, '2026-03-05 11:20:00'),
(3, 4, 'Git merge conflicts keep ruining my afternoon, help', 'Every time I merge a feature branch I get conflicts in the same files. What is a good workflow to avoid them?', 0, 0, NULL, '2026-03-08 09:10:00'),
(4, 5, 'Structuring a FastAPI project into layers properly', 'I want routers, services and repositories separated. How do you keep the service layer free of HTTP concerns?', 0, 0, NULL, '2026-03-10 15:40:00'),
(5, 2, 'Is pytest better than unittest for a small project?', 'Our team needs 80 percent coverage on the service layer. Should we pick pytest or stick with unittest?', 0, 0, NULL, '2026-03-12 13:05:00'),
(6, 3, 'Old thread about Python 2 vs Python 3 migration', 'This thread is kept for reference only. Python 2 is end of life and new projects should use Python 3.', 1, 0, NULL, '2026-02-20 12:00:00'),
(7, 4, 'Private study group: preparing for the final project', 'Only invited members can see this. Let us share progress notes and split up the backend tasks here.', 0, 1, NULL, '2026-03-15 18:00:00'),
(8, 5, 'Why does my JavaScript fetch return a pending Promise?', 'I call fetch inside a function and log the result, but I only ever see Promise pending. What am I missing?', 0, 0, NULL, '2026-03-18 20:30:00');

INSERT INTO replies (id, topic_id, author_id, content, created_at) VALUES
(1,  1, 3, 'Start with the official Python tutorial and build a tiny command line todo app.', '2026-03-02 11:00:00'),
(2,  1, 4, 'Automate the Boring Stuff is great for beginners, and it is free online.', '2026-03-02 12:30:00'),
(3,  1, 5, 'Solve one small exercise a day, consistency matters more than long sessions.', '2026-03-03 08:00:00'),
(4,  2, 2, 'INNER JOIN keeps only matching rows, LEFT JOIN keeps every row from the left table.', '2026-03-05 12:00:00'),
(5,  2, 4, 'Draw two circles: INNER is the overlap, LEFT is the whole left circle plus the overlap.', '2026-03-05 13:30:00'),
(6,  3, 2, 'Rebase your feature branch onto main often so conflicts stay small.', '2026-03-08 10:00:00'),
(7,  3, 5, 'Keep branches short lived and talk to teammates who touch the same files.', '2026-03-08 11:45:00'),
(8,  3, 3, 'Use git mergetool or your editor conflict view, it makes resolving far less painful.', '2026-03-09 09:30:00'),
(9,  4, 2, 'Services raise domain exceptions, and a global handler maps them to HTTP codes.', '2026-03-10 16:30:00'),
(10, 4, 3, 'Pass plain data into services and never import Request or Response objects there.', '2026-03-10 17:10:00'),
(11, 5, 3, 'pytest has simpler asserts and fixtures, and it runs unittest tests as well.', '2026-03-12 14:00:00'),
(12, 5, 4, 'Use pytest with pytest-cov and fail the build under 80 percent coverage.', '2026-03-12 15:20:00'),
(13, 6, 2, 'Agreed, migrate everything to Python 3 and use the 2to3 tool as a starting point.', '2026-02-21 09:00:00'),
(14, 7, 5, 'I can take the auth and users part, who wants topics and replies?', '2026-03-15 19:00:00'),
(15, 8, 3, 'fetch returns a Promise, so use await or .then to get the actual response.', '2026-03-18 21:00:00'),
(16, 8, 6, 'Buy cheap followers at my totally legit website, click now!', '2026-03-19 03:30:00');

UPDATE topics SET best_reply_id = 2  WHERE id = 1;
UPDATE topics SET best_reply_id = 4  WHERE id = 2;
UPDATE topics SET best_reply_id = 15 WHERE id = 8;

INSERT INTO reply_votes (user_id, reply_id, value) VALUES
(2, 1, 1), (4, 1, 1), (5, 1, 1),
(2, 2, 1), (3, 2, 1), (5, 2, 1),
(4, 3, 1), (2, 3, -1),
(3, 4, 1), (4, 4, 1), (5, 4, 1),
(2, 5, 1), (3, 5, 1),
(3, 6, 1), (4, 6, 1),
(2, 7, 1), (4, 7, -1),
(2, 9, 1), (4, 9, 1), (5, 9, 1),
(2, 12, 1), (5, 12, 1),
(2, 15, 1), (4, 15, 1), (5, 15, 1),
(2, 16, -1), (3, 16, -1), (4, 16, -1), (5, 16, -1);

INSERT INTO topic_members (topic_id, user_id, status) VALUES
(7, 5, 'accepted'),
(7, 2, 'invited');

INSERT INTO topic_tags (topic_id, tag_id) VALUES
(1, 1), (1, 7),
(2, 2), (2, 7),
(3, 3),
(4, 1), (4, 4),
(5, 1), (5, 6),
(6, 1),
(7, 1), (7, 4),
(8, 5), (8, 7);
