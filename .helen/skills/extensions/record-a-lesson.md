# record-a-lesson in polymorph

- The page is `wiki/agents-lessons-learned.md`. Most lessons need no article. Put one that
  does in `wiki/agents-lessons-learned/`.
- **Home** is where the rule is enforced or stated: a skill, a rule in
  `.polymorph/basecamp/AGENTS.md`, a test, or a `just` recipe. If it has to be a new hard
  rule, propose the rule to the user. If there is no Home, write "Home: none yet."
- Everything here is public: use no real paths or names.
- Set `_Last modified: YYYY-MM-DD_` on the page.
- Step 6: run `just docs`. CI also runs `factcheck lessons-index` and `factcheck
  lesson-refs`.
