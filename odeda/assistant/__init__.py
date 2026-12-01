"""An assistant over your data: the functions it may call.

`tools` is the whole surface: a short list of read-only functions over the analytics the
pages already use. The code does the arithmetic and the model does the telling, so every
number an answer quotes comes out of one of these, and each result names its source.
Nothing here edits, syncs or deletes.
"""
