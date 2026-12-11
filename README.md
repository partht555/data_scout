# Data Scout

Data Scout is a small local dataset search engine. It collects public metadata
from Hugging Face and Kaggle, stores it in SQLite, and searches it with an
inverted index and BM25 ranking. Environment setup and code formatting + function lookup help used through AI, along with setting up DB and other non code items to help make a cohesive project.

## Project structure

```text
crawler/
  crawler.py     downloads, normalizes, and stores dataset metadata
search/
  search.py      converts queries into terms and ranks matching datasets
  app.py         asks the user for a query and prints results
data/
  datascout.db   local SQLite database
```

This intentionally uses only two workflows: the crawler builds or refreshes
the database, and the search application reads that database.

## Setup

Python 3.11 or newer is required. The application uses only Python's standard
library, including `sqlite3`, so there are no third-party runtime dependencies
to install.

Download or clone the project, then open a terminal and change into the project
folder:

```shell
cd DataScout410
```

The examples below use `python`. On systems where Python 3 is named `python3`,
use `python3` instead.

Searching the included database requires no API credentials. To collect or
refresh data, copy the provided environment template:

```shell
python -c "from shutil import copyfile; copyfile('.env.example', '.env')"
```
You may also use EXPORT for bash or any other command to set the env var depending on your environment. 
Open `.env` and add the API credentials:

```text
KAGGLE_USERNAME=your_username
KAGGLE_KEY=your_key
HF_TOKEN=optional_hugging_face_token
```

The Kaggle username and key are required for the Kaggle crawler. The Hugging
Face token is optional because its public dataset API can be accessed
anonymously. The `.env` file is ignored by Git and should not be committed.

No package installation, virtual environment, or `pip` command is required.
Run the Python files directly using the commands below.

## Build or update the database

Run the crawler from the project folder:

```shell
python crawler/crawler.py
```

The crawler covers 15 broad topics and resumes completed topic/source batches.
Existing datasets are updated instead of duplicated. To run a smaller crawl:

```shell
python crawler/crawler.py --per-topic 100
```

## Search

```shell
python search/app.py
```

The application asks what dataset to find and how many results to display.
SQLite FTS5 retrieves candidates and calculates BM25. Python adds small,
transparent boosts for title/tag matches, exact phrases, popularity, and the
Kaggle usability rating.


