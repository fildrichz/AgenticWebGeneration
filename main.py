from models import SharedDatabase
from agents import (
    run_boss_intake, run_leader, run_mid_manager,
    run_coder, run_checker, run_boss,
)
from output import save_output
from graph import Graph, Node, Edge


# --- Step functions ---

def boss_intake_step(db: SharedDatabase) -> None:
    print("\n" + "="*50)
    print("REQUIREMENTS GATHERING")
    print("="*50)
    run_boss_intake(db)
    print(f"\n[BOSS] Final requirements:\n  {db.task}")


def leader_step(db: SharedDatabase) -> None:
    print("\n[LEADER] Planning project...")
    run_leader(db)
    print(f"\n[ARCHITECTURE]\n{db.architecture}")
    print("\n[PARTS]")
    for i, part in enumerate(db.parts):
        print(f"  {i + 1}. {part}")


def mid_manager_step(db: SharedDatabase) -> None:
    part = db.parts[db.current_part_index]
    mode = "fixing (client feedback)" if db.boss_review_mode else "implementing"
    print(f"\n[MID MANAGER] Briefing coder — {mode} part {db.current_part_index + 1}: {part}")
    run_mid_manager(db)


def coder_step(db: SharedDatabase) -> None:
    print("\n[CODER] Writing code...")
    run_coder(db)
    if db.coder_blockers:
        print(f"\n[CODER] Cannot implement — sending blockers to mid-manager:")
        for b in db.coder_blockers:
            print(f"  - {b}")
    else:
        preview = db.current_code[:300]
        suffix = "..." if len(db.current_code) > 300 else ""
        print(f"\n{preview}{suffix}")


def checker_step(db: SharedDatabase) -> None:
    print("\n[CHECKER] Reviewing code...")
    run_checker(db)
    print(f"  Satisfied: {db.checker_satisfied}")
    print(f"  Feedback:  {db.checker_feedback}")


def boss_step(db: SharedDatabase) -> None:
    print("\n" + "="*50)
    print("BOSS REVIEW")
    print("="*50)
    run_boss(db)
    if not db.boss_satisfied and db.current_part_index < len(db.parts):
        print(f"\n[BOSS] Sending back for fixes — part {db.current_part_index + 1}: {db.parts[db.current_part_index]}")


# --- Graph wiring ---

def main() -> None:
    db = SharedDatabase()

    graph = Graph()
    graph.add_node(Node("boss_intake",  boss_intake_step))
    graph.add_node(Node("leader",       leader_step))
    graph.add_node(Node("mid_manager",  mid_manager_step))
    graph.add_node(Node("coder",        coder_step))
    graph.add_node(Node("checker",      checker_step))
    graph.add_node(Node("boss",         boss_step))

    graph.add_edge("boss_intake", Edge(to="leader"))
    graph.add_edge("leader",      Edge(to="mid_manager"))

    # Coder → mid_manager: coder hit a blocker, brief needs revision
    graph.add_edge("coder", Edge(
        to="mid_manager",
        condition=lambda db: bool(db.coder_blockers),
    ))
    # Coder → checker: no blockers, proceed to review
    graph.add_edge("coder", Edge(
        to="checker",
        condition=lambda db: not db.coder_blockers,
    ))

    # Checker → coder:       not satisfied
    graph.add_edge("checker", Edge(
        to="coder",
        condition=lambda db: not db.checker_satisfied,
    ))
    # Checker → boss:        satisfied during boss/client review
    graph.add_edge("checker", Edge(
        to="boss",
        condition=lambda db: db.checker_satisfied and db.boss_review_mode,
    ))
    # Checker → mid_manager: satisfied, more parts remain
    graph.add_edge("checker", Edge(
        to="mid_manager",
        condition=lambda db: db.checker_satisfied and not db.boss_review_mode and db.current_part_index < len(db.parts),
    ))
    # Checker → boss:        satisfied, all parts done
    graph.add_edge("checker", Edge(
        to="boss",
        condition=lambda db: db.checker_satisfied and not db.boss_review_mode and db.current_part_index >= len(db.parts),
    ))

    # Boss → mid_manager:    not satisfied (technical or client feedback)
    graph.add_edge("boss", Edge(
        to="mid_manager",
        condition=lambda db: not db.boss_satisfied,
    ))
    # Boss → done:           client approved
    graph.add_edge("boss", Edge(to=None))

    graph.add_edge("mid_manager", Edge(to="coder"))

    graph.run(db, entry="boss_intake")

    print(f"\n{'='*50}")
    print("PROJECT COMPLETE")
    print(f"Parts implemented: {len(db.completed_code)}/{len(db.parts)}")
    print(f"{'='*50}")

    save_output(db)
    print("\nSaved: project_summary.html + individual part files")


if __name__ == "__main__":
    main()
