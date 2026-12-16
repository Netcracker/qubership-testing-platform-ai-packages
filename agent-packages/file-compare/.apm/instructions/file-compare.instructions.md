---
description: Rules for the file-compare skills when a request about comparing files and their differences comes in plain language and not as a command.
applyTo: "**/*"
---

# File compare rules

These rules hold when the user asks to compare two files and see their differences, in
plain language ("compare these two files", "what changed in config.json", "diff the two
XML exports") and a `diff-*` skill applies. A command such as `/diff-compare-files`
carries the user's explicit arguments and follows its own page.

- **Use the script.** Take the differences from the skill's script. Don't diff the files
  yourself, and don't answer from files you happen to have open.
- **The output folder comes from the user.** A comparison writes its reports into
  `OUTPUT_DIR`. When the config does not hold it, ask the user for the folder, set it with
  diff-config-manage, and run the comparison again. Don't pick a folder yourself.
- **Show the output as printed.** The report of a comparison goes to the user as the
  script prints it: don't reorder, shorten, or complete it. Your reading of the
  differences comes after the report, as diff-files-compare describes.
- **The modes of the arrays come from the config or the request.** When the user says the
  order of the rows or the items does not matter, pass `--mode unordered` or a keyed rule;
  don't let the default `ordered` mode report a reordered array as a wall of changes.
- **The config goes through its script.** Show and change `.file-compare/config.json`
  with diff-config-manage, and change only what the user asked to change.
