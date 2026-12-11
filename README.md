# Data Scout

Data Scout is a small local dataset search engine.

It works in a simple flow: 
1. The crawler queries the Hugging Face and Kaggle APIs for dataset metadata.
2. The search application searches (using BM25) the locally stored metadata using SQLite FTS5 (inverted index)

The overall workflow is:

```text
Hugging Face and Kaggle APIs
            ↓
Metadata collection and normalization
            ↓
SQLite datasets table
            ↓
FTS5 inverted index
            ↓
BM25 retrieval and Python reranking
            ↓
Ranked CLI results

```

## Folder structure (to help understand what is where)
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

## Crawler Implementation


The crawler searches predetermined 15 configured topic areas which include the likes of:  including healthcare, finance,
sports, education, transportation, cybersecurity, and natural language
processing.

The `--per-topic` value is divided between Hugging Face and Kaggle (for now this is the only 2 sources, but more can be added).
For ex, `--per-topic 100` requests up to 50 records from each source for every topic.

Metadata from the two APIs is normalized into the same database format.
Datasets are then identified by their source and source-specific ID. Existing
records are updated instead of duplicated.

The checkpoint table records completed topic and source combinations. This
allows an interrupted crawl to continue without repeating every previusly completed API
request.

## Database Contents

The SQLite db stores dataset metadata rather than the dataset files (to avoid too much space taken up)
themselves. Important fields include:

- Source and source-specific ID
- Owner and title
- Description and tags
- Dataset URL
- License
- Download and like counts
- Kaggle usability rating
- Source update timestamp
- Crawl timestamp
- Raw API metadata

SQLite triggers automatically keep the FTS5 search index synchronized when a
dataset is inserted, updated, or deleted allowing for better search

## Search and Ranking

The search application converts the users query into unique lowercase terms
These terms are combined into an FTS5 query and matched against dataset titles,
descriptions, and tags.

As mentioned earlier SQLite FTS5 maintains the inverted index and so it calculates the base BM25 score.
The fields use the following weights (Found these to be best performing) :

- Title: 8.0
- Description: 3.0
- Tags: 5.0

Python then reranks the candidates using some smal bonuses for:

- Query terms appearing in the title
- Query terms appearing in tags
- The complete query phrase appearing in the metadata
- Dataset download popularity
- Kaggle usability rating

Example output: 
Data Scout - local dataset search
Which dataset do you want to search for? basketball player statistics
How many results would you like? 3

1. NBA Player Statistics
   Source: kaggle
   URL: https://www.kaggle.com/datasets/...

   
## Setup

Python 3.11 or newer is needed for this and he application uses only Python's standard
library, including `sqlite3`, so there are no third party things needeed before hand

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

### Note to graders SKIP Straight to Search/App step, as the db is included in the repo, to prevent time spent in crawling 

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

## Evaluation and Limitations

Search quality was evaluated manually because dataset relevance depends on the
users judgements, in this case I did it for myself. For each query, the first five results were inspected and
marked relevant or not relevant.

| Query | Relevant results in top 5 |
|---|---:|
| Basketball player statistics | 5/5 |
| Clinical heart disease records | 5/5 |
| Weather observations by city | 5/5 |
| California wildfire data | 2/5 | 
| Fortnite Player Data | 0/5 | 

As we can see the mroe generic a query is it is able to match the terms pretty well. But for those that are either too specific or just outside the topics are not matched. 
This limitation is likely just due to the nature of not enough data, sources and some search algorithm deficencies but overall, it is a strong app that allows you to search within the crawled topics. Another limitation is that this is all human judgements based so there is no way to improve it on bad examples.
Additionally this project allows the addition of more sources and size of data, and even more ways to change or add onto the existing scoring, which is something to explore. But overall the search is based on lexical matching rather than semantic understanding which may be the main limitation in the end after all possible improvements. 

## AI Assistance

AI assisted tools were used for environment setup guidance, code formatting,
function lookup, debugging assistance, and database setup guidance. The final
project was coded, reviewed (this also had AI in some sense to make sure nothing was super broken) , tested, and documented by me
