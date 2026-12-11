## Code lookup rules (agy-kit: save tokens)
- For lookups like "where is X / who calls Y / which file owns Z", do not open files yourself first: ask the **ask_code** tool (question, path = absolute path of the current workspace). You get a few lines and `file:line` references back.
- Use read_file only for **the range you are about to edit**. Do not skim whole files.
- When the context is compacted, an [agy-kit] state summary is injected. Continue from it and do not redo finished work.
