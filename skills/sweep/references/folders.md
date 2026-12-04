# Sweep: folders and undeclared sources

Read when the queue's generated top lists folders awaiting a decision, or the cycle reports sources in scope that carry no status, or the vault holds no source folders at all.

**Answer the folders, then declare the sources inside them.** Two decisions in that order, because the second is meaningless until the first is settled.

Folders awaiting a decision are the generated list at the top of the queue: top-level folders no scope rule touches, so nobody has ever been asked about them. Put each to the person with its file count and take an answer, in scope with a default or out of scope. Either answer is written to `config.yaml` and takes the folder off the list for good. **Ask about a new folder the sweep it first appears**, rather than letting it sit as a number in the census, since the whole point of the third state is that "not yet asked" stops being indistinguishable from "already declined". A folder that is scratch rather than knowledge goes to the ignore list and is never counted again.

Where the vault holds no source folders at all, ask where the person's notes should live and record the answer. Do not create a tree on a guess: a structure guessed at setup is the hardest to undo, since everything filed afterwards inherits it.

Then, within the folders now in scope, the cycle reports how many sources carry no status. Present them grouped by folder and take a decision in bulk, whole folders at a time rather than note by note. Declaring writes only the status line, does not touch the timestamps and does not change the content hash, so retagging a source that is already processed rebuilds nothing.
