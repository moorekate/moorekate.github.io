---
layout: post
title: Building and Automating a NYT Connections Widget
description: Using Jekyll, Apple Shortcuts, Python, and GitHub Actions to build an event-driven data pipeline for my personal website.
tags: jekyll python automation github-actions data-engineering
---

## Overview

When spinning up my first personal website this summer, I made the decision to host it on GitHub Pages with a remote Jekyll theme. I've actually really enjoyed working with Jekyll, and I think its YAML-based formatting is simple enough for most people to pick up easily.

One thing I really wanted to try was adding my own custom functionality. I play the New York Times Connections game every day (not to brag, but my solve rate is 88%). My family even hosts a massive group chat where we send our results every day, so we can roast one another and commiserate over particularly difficult puzzles.

I thought it would be fun to build a little widget on my website that displays my most recent Connections results, alongside an archive of my previous games.

Of course, manually updating a YAML file and pushing a commit to GitHub every time I finish a puzzle is not particularly sustainable. So, naturally, this turned into a small data engineering project.

I wanted to build an event-driven pipeline that would allow me to share my Connections results directly from my phone, automatically parse and store the results, and redeploy my website — ideally without paying for or maintaining any additional infrastructure.

## Repo

My website code is available in my [GitHub repository](https://github.com/moorekate/moorekate.github.io).

The relevant files for this project are:

```text
.
├── _data/
│   └── connections.yml
├── _includes/
│   └── connections.html
├── _pages/
│   └── connections_archive.md
├── _sass/
│   └── _connections.scss
├── scripts/
│   └── update_connections.py
└── .github/
    └── workflows/
        ├── connections-test.yml
        └── deploy.yml
```

## Tutorial

### Part 1: Understanding the Jekyll theme structure

The styling for the al-folio remote theme doesn't necessarily sit directly in your website repository. Instead, Jekyll incorporates HTML, Liquid templates, and stylesheets from the theme during the build step.

Your theme configuration is defined in your website's root `_config.yml` file. In my version of al-folio, the `_modules/` directory contains the al-folio-core framework and other theme components.

There are a few things in here that might be helpful to orient yourself to:

- `_modules/al-folio-core/_layouts/`
  - Contains the HTML and Liquid templates that define the structure of different page types.
- `_modules/al-folio-core/_includes/`
  - Contains reusable components that can be incorporated into layouts and pages.
- `_modules/al-folio-core/_sass/`
  - Contains Sass partials that define the styling of different website components.
- `_modules/al-folio-core/assets/css/main.scss`
  - Acts as a stylesheet entry point for the theme.

The important thing to understand is the separation between the underlying theme and your own website code. You can extend the theme by defining your own components, stylesheets, pages, and data files without directly modifying the underlying framework.

For my Connections widget, I wanted to separate the data, presentation logic, and styling.

### Part 2: Defining the data model

Jekyll allows you to store structured data in a root-level `_data/` directory. During the build process, Jekyll makes these files accessible through the `site.data` object in Liquid.

I created a file called `_data/connections.yml` with the following structure:

```yaml
- game: 1177
  date: 2026-08-31
  mistakes: 0
  rows:
    - "🟩🟩🟩🟩"
    - "🟦🟦🟦🟦"
    - "🟪🟪🟪🟪"
    - "🟨🟨🟨🟨"

- game: 1171
  date: 2026-08-25
  mistakes: 0
  rows:
    - "🟦🟦🟦🟦"
    - "🟨🟨🟨🟨"
    - "🟩🟩🟩🟩"
    - "🟪🟪🟪🟪"
```

Each record represents an individual game, with the puzzle number serving as its natural primary key.

The records are ordered by puzzle number in descending order. This means that the first element of the YAML file is always the most recent recorded game.

I can access that game in Liquid using:

{% raw %}
```liquid
{% assign latest_game = site.data.connections | first %}
```
{% endraw %}

Or access the entire history of games using:

{% raw %}
```liquid
{% for game in site.data.connections %}
  {{ game.date }}
  {{ game.mistakes }}
{% endfor %}
```
{% endraw %}

This allows both my homepage widget and my archive page to consume the same underlying data source.

No database required!

### Part 3: Building the widget

I defined my reusable Connections component in `_includes/connections.html` and its corresponding styling in `_sass/_connections.scss`.

Jekyll includes are essentially reusable HTML components that can contain Liquid logic. Once defined, they can be incorporated into other pages or layouts using an include statement:

{% raw %}
```liquid
{% include connections.html %}
```
{% endraw %}

Within the component, I can retrieve the latest game and iterate over its rows to render the results.

A simplified example of this would be:

{% raw %}
```html
{% assign game = site.data.connections | first %}

<div class="connections-widget">
  <h3>Connections #{{ game.game }}</h3>

  <p>Mistakes: {{ game.mistakes }}</p>

  {% for row in game.rows %}
    <div class="connections-row">
      {{ row }}
    </div>
  {% endfor %}
</div>
```
{% endraw %}

The advantage of separating the widget from the underlying data is that I don't need to modify any HTML or CSS when a new puzzle is added. I only need to update the YAML file.

I also created a separate archive page in `_pages/connections_archive.md`, which can iterate over the full dataset rather than selecting only the first record.

At this point, the widget itself was functional. But I still had to manually update the data every time I played Connections.

### Part 4: Designing an automated ingestion pipeline

My initial idea was to provision a phone number through Twilio that I could text my Connections results to.

Twilio would receive the SMS, trigger a serverless function, and that function would be responsible for parsing the results and updating my GitHub repository.

This would work, but it would also introduce an additional service and a recurring cost. Given that I am essentially ingesting a handful of emojis once a day, this felt a little excessive.

I ended up using Apple Shortcuts instead.

Apple Shortcuts has the ability to make HTTP requests, which means I can effectively use my iPhone as an API client.

Even better, GitHub already provides an API endpoint that allows external applications to trigger GitHub Actions workflows.

My resulting architecture looks like this:

```mermaid
flowchart TD
    A[NYT Games App] --> B[iOS Share Sheet]
    B --> C[Apple Shortcuts]
    C -->|HTTP POST| D[GitHub REST API]
    D -->|repository_dispatch| E[GitHub Actions]
    E --> F[Python Transformation Script]
    F --> G[YAML Data File]
    G --> H[Git Commit]
    H -->|workflow_dispatch| I[Jekyll Deployment]
    I --> J[GitHub Pages]
```

I can use the infrastructure that already hosts and deploys my website to handle the ingestion and transformation of its data.

### Part 5: Configuring GitHub to receive external events

GitHub Actions supports an event called `repository_dispatch`, which allows an external application to trigger a workflow by making an authenticated HTTP request to the GitHub API.

Before building any transformation logic, I wanted to test whether I could successfully send data from my phone to GitHub.

I created a workflow called `.github/workflows/connections-test.yml`:

{% raw %}
```yaml
name: Connections Test

on:
  repository_dispatch:
    types: [connections_update]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
      - name: Print received results
        env:
          RESULTS: ${{ github.event.client_payload.results }}
        run: printf '%s\n' "$RESULTS"
```
{% endraw %}

This workflow doesn't actually modify anything in my repository. It simply listens for an event of type `connections_update` and prints the contents of the incoming payload.

The corresponding GitHub API endpoint is:

```http
POST https://api.github.com/repos/{owner}/{repo}/dispatches
```

With the following JSON request body:

```json
{
  "event_type": "connections_update",
  "client_payload": {
    "results": "Hello from my iPhone!"
  }
}
```

#### Authentication

To authenticate the request, I generated a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) through my GitHub developer settings.

A fine-grained personal access token allows you to grant an application specific permissions to interact with GitHub on your behalf.

I configured mine with the following permissions:

| Setting | Value |
|---|---|
| Repository access | Only select repositories |
| Repository | My personal website |
| Contents | Read and write |
| Metadata | Read-only |

This token is effectively a password, so it should never be committed to the repository or included in publicly shared screenshots or shortcuts.

### Part 6: Using Apple Shortcuts as an API client

If you've ever used the Shortcuts app on an iPhone, you might associate it with relatively simple automations. What I hadn't realized was that it also supports making HTTP requests with custom headers and JSON payloads.

I created a shortcut called **Update Connections**.

The first action in the shortcut is a `URL` action containing the GitHub repository dispatch endpoint.

The second action is `Get Contents of URL`, configured with the following parameters:

| Parameter | Value |
|---|---|
| Method | POST |
| Authorization header | Bearer YOUR_TOKEN |
| Content-Type header | application/json |
| Accept header | application/vnd.github+json |
| Request Body | JSON |

The JSON body contains two fields:

- `event_type`: A text field with the value `connections_update`.
- `client_payload`: A dictionary containing a text field called `results`.

I initially hardcoded the results field to a test message.

When the shortcut executes successfully, GitHub returns an HTTP `204 No Content` response. This means the API has accepted the request, although it doesn't necessarily mean the downstream workflow has completed successfully.

I could then navigate to the Actions tab in my GitHub repository and inspect the logs of the newly triggered workflow.

Seeing a message from my iPhone appear in a GitHub Actions runner was quite satisfying.

#### Connecting the shortcut to the Share Sheet

The next step was to enable the shortcut in the iOS Share Sheet.

Within the shortcut's settings, I enabled **Show in Share Sheet** and configured it to accept text input.

This exposes my shortcut as an action whenever I share compatible text from another application.

I then replaced my hardcoded test message with the `Shortcut Input` variable in the JSON request body.

Now, when I finish a Connections puzzle, I can tap Share Results and select my custom shortcut.

The raw results are sent directly to GitHub without needing to manually copy and paste anything.

### Part 7: Transforming the incoming data

The Connections share functionality generates text that looks something like this:

```text
Connections
Puzzle #1269
🟨🟨🟩🟨
🟨🟨🟨🟨
🟩🟩🟩🟩
🟦🟦🟦🟦
🟪🟪🟪🟪
```

My website, however, expects a structured YAML record containing a puzzle number, date, mistake count, and individual guesses.

I created a Python script called `scripts/update_connections.py` to handle this transformation.

The script receives the raw results through an environment variable populated by GitHub Actions:

```python
results = os.environ["CONNECTIONS_RESULTS"]
```

#### Extracting the puzzle number

The puzzle number can be extracted using a regular expression:

```python
match = re.search(r"Puzzle\s*#(\d+)", results)

if not match:
    raise ValueError("No puzzle number found")

game = int(match.group(1))
```

#### Extracting the guesses

Each guess consists of exactly four colored squares. I can extract these rows using another regular expression:

```python
rows = re.findall(
    r"(?m)^[🟨🟩🟦🟪]{4}[ \t\r]*$",
    results
)

rows = [row.strip() for row in rows]

if not 1 <= len(rows) <= 7:
    raise ValueError("Invalid number of puzzle rows")
```

#### Calculating the number of mistakes

In the shared Connections results, a correct guess is represented by a row of four identical colored squares.

An incorrect guess contains multiple colors.

This makes calculating the number of mistakes relatively straightforward:

```python
mistakes = sum(
    len(set(row)) > 1 for row in rows
)
```

#### Deriving the puzzle date

One interesting problem is that the shared results contain the puzzle number, but not necessarily the date.

I could simply assign the current date to every incoming record, but this would mean I couldn't accurately backfill historical games.

Instead, I use a known puzzle number and its corresponding date as a reference point.

```python
from datetime import date, timedelta

BASE_GAME = 1177
BASE_DATE = date(2026, 8, 31)

game_date = BASE_DATE + timedelta(
    days=game - BASE_GAME
)
```

This assumes that Connections puzzle numbers increment sequentially every day.

It also decouples the date of the puzzle from the date of ingestion, which is useful if I forget to submit a result or decide to backfill older games.

### Part 8: Updating the YAML file

Once I've extracted and derived all the necessary fields, I can construct a new YAML record.

```python
entry = (
    f"- game: {game}\n"
    f"  date: {game_date}\n"
    f"  mistakes: {mistakes}\n"
    f"  rows:\n"
)

for row in rows:
    entry += f'    - "{row}"\n'

entry += "\n"
```

I opted to construct the entry directly rather than introduce a YAML serialization library. My data structure is small and predictable, and this approach allows me to preserve the existing comments and formatting in my file.

There are two additional considerations when inserting a new record.

#### Idempotency

I don't want to create duplicate records if I accidentally share the same puzzle twice.

Since the puzzle number serves as a natural primary key, I can check whether it already exists before writing anything to the file.

```python
if re.search(
    rf"(?m)^- game:\s*{game}\s*$", content
):
    print(f"Game {game} already exists")
    return
```

Repeated submissions of the same puzzle will therefore have no effect on the underlying dataset.

#### Record ordering

My homepage widget always displays the first record in the YAML file.

Rather than blindly appending or prepending new records, I find the appropriate insertion point based on the puzzle number.

```python
existing_games = list(
    re.finditer(
        r"(?m)^- game:\s*(\d+)[ \t]*$",
        content
    )
)

for existing in existing_games:
    if game > int(existing.group(1)):
        position = existing.start()

        content = (
            content[:position]
            + entry
            + content[position:]
        )

        break
else:
    content = content.rstrip() + "\n\n" + entry
```

This ensures that backfilling an older game doesn't accidentally replace the most recent game displayed on my homepage.

Finally, I write the updated contents back to the file:

```python
FILE.write_text(content, encoding="utf-8")
```

### Part 9: Orchestrating the pipeline with GitHub Actions

Once I had tested the Python script locally, I replaced my initial test workflow with a workflow responsible for running the complete ingestion pipeline.

The workflow has two permissions:

```yaml
permissions:
  contents: write
  actions: write
```

The first allows the workflow to commit changes to my repository. The second allows it to trigger my existing deployment workflow.

I also configured a concurrency group:

```yaml
concurrency:
  group: connections-update
  cancel-in-progress: false
```

This prevents two Connections update jobs from running simultaneously and attempting to modify the same file at the same time.

For this particular use case, where I am submitting individual puzzle results, this is sufficient. GitHub Actions concurrency groups should not, however, be treated as a durable message queue, since pending runs can be replaced by newer submissions.

The workflow checks out the latest version of my main branch, sets up Python, and executes the transformation script.

{% raw %}
```yaml
- name: Checkout repository
  uses: actions/checkout@v4
  with:
    ref: main

- name: Setup Python
  uses: actions/setup-python@v5
  with:
    python-version: "3.13"

- name: Update Connections YAML
  env:
    CONNECTIONS_RESULTS: ${{ github.event.client_payload.results }}
  run: python scripts/update_connections.py
```
{% endraw %}

Once the script finishes, the workflow checks whether the YAML file has changed.

```yaml
- name: Commit and push results
  id: commit
  run: |
    git config user.name "github-actions[bot]"
    git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

    git add _data/connections.yml

    if git diff --cached --quiet; then
      echo "No changes to commit"
      echo "changed=false" >> "$GITHUB_OUTPUT"
    else
      git commit -m "Update Connections results"
      git push origin main
      echo "changed=true" >> "$GITHUB_OUTPUT"
    fi
```

The workflow also exposes an output indicating whether any changes were committed. This allows subsequent steps to execute conditionally.

### Part 10: Automatically redeploying the website

One interesting behavior of GitHub Actions is that commits made using the automatically generated `GITHUB_TOKEN` do not ordinarily trigger other push-based workflows.

This is intentional, as it prevents workflows from accidentally triggering one another recursively.

However, in my case, I specifically want the ingestion workflow to trigger my existing website deployment workflow.

Fortunately, my deployment workflow already supports `workflow_dispatch`, which allows it to be triggered explicitly.

I added the following final step to my Connections workflow:

{% raw %}
```yaml
- name: Trigger website deployment
  if: steps.commit.outputs.changed == 'true'
  env:
    GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
  run: gh workflow run deploy.yml --ref main
```
{% endraw %}

This uses the GitHub CLI to trigger my existing Jekyll deployment workflow.

By keeping ingestion and deployment separate, I don't have to duplicate any of the logic responsible for installing dependencies, building the website, or publishing it to GitHub Pages.

It also means that duplicate submissions won't trigger unnecessary website rebuilds.

## Testing

I approached this project by testing each component independently before connecting the entire pipeline.

First, I tested the HTTP request from Apple Shortcuts using a hardcoded message. Once I confirmed that GitHub was receiving the message, I replaced it with the actual Connections share input.

Next, I tested the Python script locally by supplying a sample result as an environment variable:

```bash
CONNECTIONS_RESULTS='Connections
Puzzle #1269
🟨🟨🟩🟨
🟨🟨🟨🟨
🟩🟩🟩🟩
🟦🟦🟦🟦
🟪🟪🟪🟪' python3 scripts/update_connections.py
```

I could then inspect the changes to my YAML file using:

```bash
git diff -- _data/connections.yml
```

I also ran the same submission multiple times to verify that duplicate records were not being created.

The final integration test is to submit a real puzzle from my phone, verify that the automated commit appears in my repository, and confirm that the website deployment completes successfully.

## Infrastructure and Cost

One of my favorite aspects of this project is that it doesn't require any additional paid infrastructure.

| Component | Responsibility | Cost |
|---|---|---|
| Apple Shortcuts | API client | Free |
| GitHub REST API | Event ingestion | Free |
| GitHub Actions | Compute and orchestration | Free for standard hosted runners in public repositories |
| Python | Data transformation | Free |
| YAML | Data storage | Free |
| Jekyll | Static site generation | Free |
| GitHub Pages | Website hosting | Free |

There is no dedicated backend, database server, or cloud function to maintain.

## Final Thoughts

What started as a little custom website widget ended up incorporating quite a few familiar data engineering concepts:

- Event-driven ingestion
- API authentication
- Data transformation
- Schema design
- Idempotency
- Historical backfills
- Concurrency management
- Workflow orchestration
- Automated deployment

Admittedly, building a data pipeline to ingest four to seven rows of emojis per day is probably overengineering the problem. But that's part of the fun of having a personal website.

I also really enjoyed discovering that Apple Shortcuts can function as an API client. There are quite a few other things I could see myself automating using this same pattern, such as updating a reading list, recording other daily puzzle results, or publishing little updates to my website directly from my phone.

And the entire thing runs on infrastructure I was already using.

Sometimes your iPhone is your ingestion layer, GitHub Actions is your compute layer, and a YAML file is all the database you need.