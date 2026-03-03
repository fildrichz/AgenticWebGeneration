from dataclasses import dataclass
from typing import Callable, Optional
from models import SharedDatabase
from logger import logger


@dataclass
class Node:
    name: str
    fn: Callable[[SharedDatabase], None]


@dataclass
class Edge:
    to: Optional[str]  # None = terminal
    condition: Optional[Callable[[SharedDatabase], bool]] = None


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, Node] = {}
        self.edges: dict[str, list[Edge]] = {}

    def add_node(self, node: Node) -> None:
        self.nodes[node.name] = node
        self.edges[node.name] = []

    def add_edge(self, from_name: str, edge: Edge) -> None:
        self.edges[from_name].append(edge)

    def run(self, db: SharedDatabase, entry: str) -> None:
        current: Optional[str] = entry
        steps = 0

        while current is not None and current in self.nodes:
            logger.section(f"STEP {steps + 1}: {current.upper()}")
            self.nodes[current].fn(db)

            next_node: Optional[str] = None
            for edge in self.edges.get(current, []):
                if edge.condition is None or edge.condition(db):
                    next_node = edge.to
                    break

            if next_node is not None:
                logger.message("GRAPH", next_node.upper(), f"Transitioning from {current} → {next_node}")
            else:
                logger.message("GRAPH", "DONE", f"Terminal reached after {steps + 1} steps")

            current = next_node
            steps += 1
