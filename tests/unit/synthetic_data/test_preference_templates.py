"""A single preference pair shares its question and completion template."""

import pytest

from codomyrmex.synthetic_data.generator import SyntheticDataGenerator


def test_template_formats_both_answers():
    generator = SyntheticDataGenerator()
    pairs = generator.generate_preference_pairs(
        n_pairs=8,
        templates=["A {question} -> {answer}", "B {question} -> {answer}"],
        seed=4,
    )
    for pair in pairs:
        chosen, winner = pair["chosen"].split(" -> ")
        rejected, loser = pair["rejected"].split(" -> ")
        assert chosen == rejected
        assert chosen in {f"A {pair['prompt']}", f"B {pair['prompt']}"}
        assert winner != loser


def test_empty_template_list_is_invalid():
    with pytest.raises(ValueError, match="templates"):
        SyntheticDataGenerator().generate_preference_pairs(templates=[])


@pytest.mark.parametrize("template", ["{question}", "{{answer}}", "{answer:.0s}"])
def test_template_must_distinguish_the_answers(template):
    with pytest.raises(ValueError, match="answer"):
        SyntheticDataGenerator().generate_preference_pairs(
            n_pairs=1, templates=[template], seed=4
        )
