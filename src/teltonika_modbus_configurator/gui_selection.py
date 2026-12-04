"""Selection helpers shared by project and bulk tables."""


def selected_numeric_indices(selection) -> list[int]:
    indices = set()
    for iid in selection:
        try:
            index = int(iid)
        except (ValueError, TypeError):
            continue
        if index >= 0:
            indices.add(index)
    return sorted(indices, reverse=True)


def single_numeric_index(selection):
    if len(selection) != 1:
        return None
    indices = selected_numeric_indices(selection)
    return indices[0] if indices else None


def enable_multiselect(tree):
    tree.configure(selectmode="extended")

    def select_all(_event):
        rows = []

        def visit(parent):
            for iid in tree.get_children(parent):
                rows.append(iid)
                visit(iid)

        visit("")
        tree.selection_set(rows)
        return "break"

    tree.bind("<Control-a>", select_all)
    tree.bind("<Control-A>", select_all)


def restore_selection(tree, selection):
    remaining = [iid for iid in selection if tree.exists(iid)]
    if remaining:
        tree.selection_set(remaining)
