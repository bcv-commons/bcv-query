from macula.poetry_lines import split_block


def test_split_keeps_bsb_lines_in_source_order():
    # words 0-1 on line 10, words 2-4 on line 11
    assert split_block([10, 11], {0: {10}, 1: {10}, 2: {11}, 3: {11}, 4: {11}}, 0, 4) == [0, 0, 1, 1, 1]


def test_word_linked_from_the_other_line_is_moved_not_overlapped():
    # word 1 is linked from line 11 but lies between words of line 10: it goes to line 10
    out = split_block([10, 11], {0: {10}, 1: {11}, 2: {10}, 3: {11}, 4: {11}}, 0, 4)
    assert out == [0, 0, 0, 1, 1]


def test_unlinked_word_goes_with_the_next_linked_word():
    assert split_block([10, 11], {0: {10}, 2: {11}}, 0, 2) == [0, 1, 1]
