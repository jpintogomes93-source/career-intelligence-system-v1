# profile/

Your professional profile: the reference for every agent. Do this **before** running the agents.

1. Copy the template: `Copy-Item profile\MASTER_PROFILE.template.md profile\MASTER_PROFILE.md`
2. Open Claude (on claude.ai or in Claude Code) and paste this prompt:

   > Act as a senior career consultant specialised in the tech market. Don't assume you know my skills or my seniority.
   > Interview me, one question at a time, about what I really did each day, beyond my CV. Question vague answers.
   > Label each skill as proven by experience, training, theoretical knowledge, brief contact or to develop.
   > At the end, fill in the `MASTER_PROFILE.template.md` template with me. Check it with me before you treat it as final.

3. Share your CV and your LinkedIn profile when it asks for them. Leave out confidential information about the companies you worked for.
4. Review the result carefully and save it as `profile/MASTER_PROFILE.md`.
5. Copy the roles (section 8) to `config/prefilter.toml` and the salary (section 13) to `config/ranking.toml`.

`MASTER_PROFILE.md` and the `raw/` folder (CV and other documents) **never go to Git**: `.gitignore` already excludes them.

The full project brief, with the original instructions for the interview, is in `docs/PROJECT_BRIEF.md` (section 2).
