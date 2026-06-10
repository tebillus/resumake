

`uv sync` to install dependencies

copy `.env.example` to `.env`, add your api key

fill in `config.json` with your personal information


and the rest:


you just run the scripts


`./resumake.sh <link or .txt file>` makes a resume and a cover letter for a given job posting, putting it into a folder in output and creating a `latest` symlink for the directory

`./corr.sh "quote" [directory (optional)]` corrects the material that is made if the first run didn't get it right

`./question "quote" <# of words> [dir (optional)]` answers questions according to what's in the config file or the resume


the `(optional)` elements default to the latest folder (via symlink) if not used in the command


`config.json` is where you can get an llm to scan through the projects you want included in your resume, and include work experience or places of employment

`./search.sh` conducts searches with omp to look for job postings

`./searcho.sh` conducts the same searches with opencode

both use `agentsearch.md` as the backbone for their searches; it has the instructions for a given llm to follow


the searches made are logged in a json file timestamped to the minute

after the search is done you can exit the llm harness and run `cat jobsfound-*.json` to output the links in the terminal, and then you can ctrl-click to go to the links w/ whatever your default browser is

you can modify the types of jobs you're looking for by modifying the job interests in agentsearch.md

the scripts that make the resume and cover letter (the .py files in scripts/ specifically) call gpt-4o-mini under the hood at least if you're using openrouter lol; each use is something under a cent

those scripts (`scripts/*.py`) are also designed to make one-page resumes, and have a template that the cover letters follow within them that you can change


anything else (special configurations) can be added w/ a good ol' llm


have fun!


