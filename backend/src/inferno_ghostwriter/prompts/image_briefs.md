Post title: $title

Say what each of these $count in-body images must deliver. The whole post is in the system prompt, inside <post>.

$slots

The relations to choose from (pick the one the passage is really about):
$relations

For every image, in the order listed, return its `slot_id` exactly as written, then:
- `claim`: the one thing a reader should understand from the picture alone, as a full sentence that states a point. "Random folds leak the future, so the model looks better than it is" is a claim; "Cross-validation" is not.
- `parts`: the 2-8 named things the picture must show, as short labels in the post's own words, in the order the text gives them.
- `relation`: how those parts relate.
- `anchor`: 5-20 words copied exactly from the post, the sentence this picture serves.
