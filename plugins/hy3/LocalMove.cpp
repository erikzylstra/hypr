// Opt-in local and workspace-root directional movement for hy3.
// Compiled inside the pinned hy3 build; never infer containers from geometry.
#include <cmath>
#include <iterator>

#include <hyprland/src/desktop/state/FocusState.hpp>
#include <hyprland/src/desktop/view/window/WindowGroupMembership.hpp>
#include <hyprland/src/managers/fullscreen/FullscreenController.hpp>

#include "Hy3Layout.hpp"

static Hy3Node* movableLeaf(Hy3Layout& layout) {
	auto window = Desktop::focusState()->window();
	auto ws = layout.workspace();
	if (!window || !ws || window->m_workspace != ws || window->isFloating()
	    || window->grouping().group() || Fullscreen::controller()->hasFullscreen(ws))
		return nullptr;

	auto* node = layout.getNodeFromWindow(window.get());
	// Do not silently turn a selected group into an operation on one of its leaves.
	if (!node || !node->is_target() || layout.getWorkspaceFocusedNode(ws.get()) != node)
		return nullptr;

	// Tabbed, locked, swallowed, or expanded ancestors have different semantics.
	// Leave them untouched rather than extracting hidden/contained windows.
	for (auto* ancestor = node->parent.get(); ancestor; ancestor = ancestor->parent.get()) {
		auto& group = ancestor->as_group();
		if (group.isTab() || group.locked || group.containment
		    || group.expand_focused != ExpandFocusType::NotExpanded)
			return nullptr;
	}
	return node;
}

// Move within this split, either one sibling (local) or to its outer edge (root).
static bool placeWithinSplit(Hy3Node& node, ShiftDirection direction, bool edge) {
	auto* parent = node.parent.get();
	if (!parent) return false;
	auto& group = parent->as_group();
	if (!group.isSplit() || group.children.size() < 2) return false;
	auto it = group.findChild(node);
	if (it == group.children.end()) return false;

	const bool forward = direction == ShiftDirection::Right || direction == ShiftDirection::Down;
	const auto axis = direction == ShiftDirection::Up || direction == ShiftDirection::Down
	                    ? Hy3GroupLayout::SplitV : Hy3GroupLayout::SplitH;
	if (group.layout == axis) {
		// Reorder siblings as a whole; never enter a neighboring container.
		if (forward) {
			auto next = std::next(it);
			if (next == group.children.end()) return false;
			group.children.splice(edge ? group.children.end() : std::next(next), group.children, it);
		} else {
			if (it == group.children.begin()) return false;
			group.children.splice(edge ? group.children.begin() : std::prev(it), group.children, it);
		}
	} else {
		// H[A,B,C] -> V[H[A,C],B], or H[A,H[B,C]] -> H[A,V[C,B]].
		// Keep the parent object and its size_ratio: its enclosing region is fixed.
		const auto remaining_count = group.children.size() - 1;
		double remaining_ratio = 0;
		for (const auto& child: group.children) {
			if (child.get() == &node) continue;
			if (!std::isfinite(child->size_ratio) || child->size_ratio < 0) return false;
			remaining_ratio += child->size_ratio;
		}
		if (remaining_ratio <= 0) return false;

		auto rest = remaining_count > 1 ? Hy3Node::create(group.layout) : UP<Hy3Node>{};
		auto leaf = group.extractChildRaw(it);
		if (rest) {
			auto& siblings = rest->as_group();
			while (!group.children.empty()) {
				auto child = group.extractChildRaw(group.children.begin());
				// hy3 ratios sum to child count, not 1. Preserve relative sizes.
				child->size_ratio *= remaining_count / remaining_ratio;
				siblings.insertChild(std::move(child));
			}
			siblings.group_focused = false;
		} else {
			rest = group.extractChildRaw(group.children.begin());
		}
		leaf->size_ratio = rest->size_ratio = 1.0f;
		group.setLayout(axis);
		if (forward) {
			group.insertChild(std::move(rest));
			group.insertChild(std::move(leaf));
		} else {
			group.insertChild(std::move(leaf));
			group.insertChild(std::move(rest));
		}
	}
	return true;
}

// Take a leaf out of its split, keep the remaining siblings' relative sizes, and
// remove the empty/singleton containers it leaves behind, stopping BEFORE
// `stop`. General collapseParents() can promote a remaining tabbed/locked
// sibling into `stop` and make a later insertion land inside that protected
// group. Returns null, with the tree untouched, if the leaf cannot be detached.
static UP<Hy3Node> detachLeaf(Hy3Node& node, Hy3Node* stop) {
	auto* parent = node.parent.get();
	if (!parent || !parent->as_group().isSplit()) return nullptr;
	auto& group = parent->as_group();
	double remaining_ratio = 0;
	for (const auto& child: group.children) {
		if (child.get() == &node) continue;
		if (!std::isfinite(child->size_ratio) || child->size_ratio < 0) return nullptr;
		remaining_ratio += child->size_ratio;
	}
	auto leaf = group.extractChildRaw(node);
	if (!leaf) return nullptr;
	for (auto& child: group.children) {
		child->size_ratio = remaining_ratio > 0
		    ? child->size_ratio * group.children.size() / remaining_ratio : 1.0f;
	}
	while (parent != stop) {
		auto* grand = parent->parent.get();
		if (!grand) break;
		auto& owner = grand->as_group();
		auto& children = parent->as_group().children;
		if (children.empty()) {
			auto removed = owner.extractChildRaw(*parent);
			double sum = 0;
			for (const auto& child: owner.children) sum += child->size_ratio;
			for (auto& child: owner.children)
				child->size_ratio = sum > 0 ? child->size_ratio * owner.children.size() / sum : 1.0f;
		} else if (children.size() == 1) {
			auto remaining = parent->as_group().extractChildRaw(children.begin());
			auto removed = owner.replaceChild(owner.findChild(*parent), std::move(remaining));
		} else break;
		parent = grand;
	}
	leaf->size_ratio = 1.0f;
	return leaf;
}

static void finishMove(Hy3Layout& layout, Hy3Node& node) {
	node.updateTabBarRecursive();
	node.focus(false, Desktop::FOCUS_REASON_KEYBIND);
	layout.recalcGeometry();
}

void Hy3Layout::shiftWindowLocal(ShiftDirection direction) {
	auto* node = movableLeaf(*this);
	// Singletons and local boundaries deliberately do not imply ancestor escape.
	if (node && placeWithinSplit(*node, direction, false)) finishMove(*this, *node);
}

void Hy3Layout::shiftWindowRoot(ShiftDirection direction) {
	auto* node = movableLeaf(*this);
	if (!node) return;
	auto* top = this->getWorkspaceRootGroup(this->workspace().get());
	if (!top || !top->is_group() || !top->as_group().isSplit()) return;

	// A lone window, even inside several explicit singleton groups, is a no-op.
	int count = 0;
	for ([[maybe_unused]] auto& window: top->windows()) {
		if (++count == 2) break;
	}
	if (count < 2) return;

	bool promoted = node->parent.get() != top;
	if (promoted) {
		auto leaf = detachLeaf(*node, top);
		if (!leaf) return;
		top->as_group().insertChild(std::move(leaf));
	}

	// Now the focused leaf is a direct child of the workspace split. Same-axis
	// moves go straight to its edge; perpendicular moves wrap all other children.
	if (placeWithinSplit(*node, direction, true) || promoted) finishMove(*this, *node);
}

// Join the neighbouring region in a direction. The neighbour is the sibling
// adjacent to this leaf's branch in the nearest enclosing split on that axis.
//  - neighbour is a container: the leaf becomes one of its children;
//  - neighbour is a window: the two share the neighbour's region, stacked on
//    the perpendicular axis: H[A,B,C], C left -> H[A,V[B,C]].
// Nothing else is resized or regrouped. No neighbour on this workspace, or a
// tabbed/locked/contained/expanded neighbour, is a no-op.
void Hy3Layout::shiftWindowInto(ShiftDirection direction) {
	auto* node = movableLeaf(*this);
	if (!node) return;
	const bool forward = direction == ShiftDirection::Right || direction == ShiftDirection::Down;
	const bool vertical = direction == ShiftDirection::Up || direction == ShiftDirection::Down;
	const auto axis = vertical ? Hy3GroupLayout::SplitV : Hy3GroupLayout::SplitH;
	const auto stacked = vertical ? Hy3GroupLayout::SplitH : Hy3GroupLayout::SplitV;

	Hy3Node* branch = node;
	Hy3Node* owner = nullptr;
	Hy3Node* neighbour = nullptr;
	for (; branch->parent.get(); branch = branch->parent.get()) {
		auto& group = branch->parent->as_group();
		if (group.layout != axis) continue;
		auto it = group.findChild(*branch);
		if (it == group.children.end()) return;
		if (forward ? std::next(it) == group.children.end() : it == group.children.begin()) continue;
		owner = branch->parent.get();
		neighbour = (forward ? std::next(it) : std::prev(it))->get();
		break;
	}
	if (!neighbour) return;

	if (neighbour->is_group()) {
		auto& target = neighbour->as_group();
		if (!target.isSplit() || target.locked || target.containment
		    || target.expand_focused != ExpandFocusType::NotExpanded)
			return;
		auto leaf = detachLeaf(*node, owner);
		if (!leaf) return;
		// Along the movement axis enter at the near end; otherwise go next to
		// the window that was last focused in there.
		auto position = target.children.end();
		if (target.layout == axis) {
			if (forward) position = target.children.begin();
		} else if (target.focused_child) {
			position = target.findChild(*target.focused_child);
			if (position != target.children.end()) ++position;
		}
		target.insertChild(position, std::move(leaf));
	} else if (branch == node && owner->as_group().children.size() == 2) {
		// The pair is alone in its split: restack that split instead of
		// leaving a redundant single-child container behind.
		auto& group = owner->as_group();
		auto leaf = group.extractChildRaw(*node);
		if (!leaf) return;
		group.setLayout(stacked);
		group.insertChild(std::move(leaf));
	} else {
		auto leaf = detachLeaf(*node, owner);
		if (!leaf) return;
		auto& group = owner->as_group();
		auto wrapper = Hy3Node::create(stacked);
		auto& pair = wrapper->as_group();
		// replaceChild gives the wrapper the neighbour's share of the split.
		auto old = group.replaceChild(group.findChild(*neighbour), std::move(wrapper));
		pair.insertChild(std::move(old));
		pair.insertChild(std::move(leaf));
		pair.group_focused = false;
	}
	// If the neighbour's region is now all that is left of a nested split, drop
	// that single-child shell. The workspace split itself always stays.
	auto& emptied = owner->as_group();
	if (emptied.children.size() == 1 && !owner->is_root_group() && owner->parent.get()
	    && owner->parent->as_group().isSplit()) {
		auto& outer = owner->parent->as_group();
		auto only = emptied.extractChildRaw(emptied.children.begin());
		auto removed = outer.replaceChild(outer.findChild(*owner), std::move(only));
	}
	finishMove(*this, *node);
}
