from mapf.constraints import AgentConstraint, ConstraintTable


def test_empty_table() -> None:
    table = ConstraintTable()
    assert len(table) == 0
    assert table.max_constraint_time == -1
    assert table.latest_vertex_constraint_at(3) == -1
    assert not table.is_vertex_forbidden(3, 0)


def test_vertex_and_edge_lookup() -> None:
    table = ConstraintTable()
    table.add_vertex(5, 2)
    table.add_vertex(5, 7)
    table.add_edge(1, 2, 4)

    assert table.is_vertex_forbidden(5, 2)
    assert table.is_vertex_forbidden(5, 7)
    assert not table.is_vertex_forbidden(5, 3)
    assert table.is_edge_forbidden(1, 2, 4)
    assert not table.is_edge_forbidden(2, 1, 4)  # edge constraints are directed
    assert not table.is_edge_forbidden(1, 2, 3)
    assert table.latest_vertex_constraint_at(5) == 7
    assert table.max_constraint_time == 7  # the edge affects t=5 < 7

    table.add_edge(1, 2, 9)
    assert table.max_constraint_time == 10


def test_add_agent_constraint() -> None:
    table = ConstraintTable()
    table.add(AgentConstraint.vertex(0, 4, 3))
    table.add(AgentConstraint.edge(0, 4, 5, 6))
    assert table.is_vertex_forbidden(4, 3)
    assert table.is_edge_forbidden(4, 5, 6)
