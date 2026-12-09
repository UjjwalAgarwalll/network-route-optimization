# Network Route Optimization API

Hi! This is my solution to this Python exercise.

The idea is simple: you have a bunch of servers (nodes), and links between them
(edges) where each link has a latency. The API lets you register those servers
and links, ask for the fastest route between any two servers, and look back at
the routes that were searched earlier.

I built it with **Django** and **Django REST Framework**, since that's the stack
I work with day to day. It uses SQLite, so there's no database to set up.

---

## What's covered

All four required APIs from the exercise, plus the optional ones:

| Method | URL                | What it does                                       |
|--------|--------------------|----------------------------------------------------|
| POST   | `/nodes`           | Add a server                                       |
| POST   | `/edges`           | Connect two servers with a latency                 |
| POST   | `/routes/shortest` | Find the lowest-latency route between two servers  |
| GET    | `/routes/history`  | See past route searches, with filters              |
| GET    | `/nodes`           | List all servers *(optional)*                      |
| GET    | `/edges`           | List all connections *(optional)*                  |
| DELETE | `/nodes/{id}`      | Remove a server and its connections *(optional)*   |
| DELETE | `/edges/{id}`      | Remove a connection *(optional)*                   |

The request and response formats follow the exercise document exactly, URLs
included (no trailing slash).

---

## Running it locally

You'll need Python 3.10 or newer.

```bash
cd network_routes

# create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate          # on Windows: venv\Scripts\activate

# install dependencies
pip install -r requirements.txt

# set up the database and start the server
python manage.py migrate
python manage.py runserver
```

The API will be running at **http://127.0.0.1:8000**.

### Running the tests

```bash
python manage.py test routing
```

There are 17 tests covering the happy paths and the error cases listed in the
exercise: duplicates, missing fields, invalid latency, unknown nodes, no path
found, history filters, and so on.

---

## Trying it out

Here's a quick walkthrough you can paste into a terminal once the server is up.

**1. Add a few servers**

```bash
curl -X POST localhost:8000/nodes -H 'Content-Type: application/json' -d '{"name": "ServerA"}'
curl -X POST localhost:8000/nodes -H 'Content-Type: application/json' -d '{"name": "ServerB"}'
curl -X POST localhost:8000/nodes -H 'Content-Type: application/json' -d '{"name": "ServerD"}'
```

**2. Connect them**

```bash
curl -X POST localhost:8000/edges -H 'Content-Type: application/json' \
  -d '{"source": "ServerA", "destination": "ServerB", "latency": 12.5}'

curl -X POST localhost:8000/edges -H 'Content-Type: application/json' \
  -d '{"source": "ServerB", "destination": "ServerD", "latency": 10.9}'
```

**3. Find the fastest route**

```bash
curl -X POST localhost:8000/routes/shortest -H 'Content-Type: application/json' \
  -d '{"source": "ServerA", "destination": "ServerD"}'
```

```json
{"total_latency": 23.4, "path": ["ServerA", "ServerB", "ServerD"]}
```

If the two servers aren't connected, you get a `404` with
`{"error": "No path exists between ServerA and ServerD"}`.

**4. Check the history**

```bash
curl 'localhost:8000/routes/history?source=ServerA&limit=10'
```

History supports these optional filters:

- `source` / `destination`: filter by server name
- `limit`: how many records to return (1 to 1000)
- `date_from` / `date_to`: a plain date like `2026-02-20` or a full timestamp
  like `2026-02-20T14:32:00Z`. A plain `date_to` includes that whole day.

---

## How errors look

Every error comes back in the same shape, so it's easy to handle on the client side:

```json
{"error": "Node 'ServerA' already exists."}
```

For validation errors (`400`), I also include a `details` object with the
field-by-field messages, in case more than one thing is wrong.

---

## How the code is organised

```
network_routes/
├── config/              Django settings and root URLs
└── routing/
    ├── models.py        Node, Edge and RouteQuery (the history table)
    ├── serializers.py   Input validation and response formats
    ├── services.py      The shortest-path logic (Dijkstra)
    ├── views.py         The API endpoints
    ├── exceptions.py    Keeps every error in the {"error": ...} format
    ├── urls.py
    └── tests.py
```

I kept the shortest-path logic in `services.py` instead of inside the view, so
it's easy to read, test and change on its own.

---

## Decisions I made along the way

The exercise left a few things open, so here's what I went with and why:

- **Connections are one-way.** An edge from `ServerA` to `ServerB` doesn't mean
  you can go back from `ServerB` to `ServerA`. Network latency isn't always the
  same in both directions, so if a link works both ways, you add both edges.
  Adding the same source → destination pair twice is treated as a duplicate.

- **Dijkstra's algorithm for the shortest route.** Latency is always positive
  (I check this in the API and also with a database constraint), which is
  exactly the case Dijkstra is designed for. It runs in O((V + E) log V).

- **A server can't connect to itself.** A self-loop never makes a route
  faster, so I reject it.

- **Only successful searches go into history.** The sample history in the
  exercise always has a path and latency, so failed searches aren't saved.

- **History is shown newest first.** That way `limit=10` gives you the 10 most
  recent searches, which felt more useful.

- **History survives deletions.** I store server names in the history table
  instead of linking to the server, so deleting a server doesn't wipe out
  past searches.

- **Same server as source and destination** returns a latency of `0` with just
  that server in the path.

- **No authentication**, since the exercise didn't ask for it.

---

## What I'd improve with more time

- **Cache the graph.** Right now every route search reads all the edges from the
  database. That's fine at this size, but for a large network I'd cache the
  graph in memory or Redis and refresh it whenever a node or edge changes.
- **Paginate the list endpoints** (`/nodes`, `/edges`, `/routes/history`).
- **Add API docs** with Swagger, using `drf-spectacular`.
- **Use Docker and PostgreSQL** for anything beyond local testing.

Thanks for taking the time to review this!
