<script lang="ts">
	import { flushSync, untrack } from 'svelte';
	import { flip } from 'svelte/animate';
	import { arrangeWidgets, enabledWidgetIds, moveItem, type WidgetItem } from '#lib/card.js';
	import { fmt, t } from '#lib/i18n/index.js';
	import type { WidgetInfo } from '#lib/types.js';

	interface Props {
		available: WidgetInfo[];
		widgets: string[];
	}

	let { available, widgets = $bindable() }: Props = $props();
	const uid = $props.id();

	let items = $state<WidgetItem[]>(untrack(() => arrangeWidgets(available, widgets)));
	// Translated labels can change while the user has unsaved ordering and visibility edits.
	const labels = $derived(new Map(available.map((item) => [item.id, item])));
	let announcement = $state('');
	/** Keyboard "pick up" state. */
	let grabbed = $state<{ id: string; origin: number } | null>(null);
	/** Pointer drag state. */
	let drag = $state<{ id: string; pointerId: number; startY: number; offset: number } | null>(null);
	let listEl: HTMLOListElement | undefined = $state();
	const handles: Record<string, HTMLButtonElement> = {};
	let moving = false;

	const reduceMotion =
		typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

	function indexOf(id: string): number {
		return items.findIndex((i) => i.id === id);
	}

	function nameOf(id: string): string {
		const item = items[indexOf(id)];
		return item ? (item.known ? (labels.get(id)?.name ?? item.name) : `${item.name} (${t.studio.widgetUnknown})`) : id;
	}

	function say(template: string, id: string) {
		announcement = fmt(template, { name: nameOf(id), pos: indexOf(id) + 1, total: items.length });
	}

	function commit(next: WidgetItem[]) {
		items = next;
		widgets = enabledWidgetIds(next);
	}

	/** Move an item and keep keyboard focus on `refocus` (DOM moves drop focus). */
	function move(id: string, to: number, refocus?: () => HTMLElement | null | undefined): boolean {
		const from = indexOf(id);
		if (from < 0 || to < 0 || to >= items.length || to === from) return false;
		moving = true;
		commit(moveItem(items, from, to));
		flushSync();
		refocus?.()?.focus();
		moving = false;
		return true;
	}

	function toggle(id: string, enabled: boolean) {
		commit(items.map((i) => (i.id === id ? { ...i, enabled } : i)));
	}

	function moveBy(id: string, delta: -1 | 1, action: 'up' | 'down') {
		const moved = move(id, indexOf(id) + delta, () => {
			const row = listEl?.querySelector<HTMLElement>(`li[data-id="${CSS.escape(id)}"]`);
			const same = row?.querySelector<HTMLButtonElement>(`button[data-action="${action}"]`);
			return same && !same.disabled ? same : handles[id];
		});
		if (moved) say(t.studio.widgetMoved, id);
	}

	// ---------------------------------------------------------------- keyboard reordering
	function onHandleKeydown(event: KeyboardEvent, id: string) {
		if (event.key === ' ' || event.key === 'Enter') {
			event.preventDefault();
			if (grabbed?.id === id) {
				grabbed = null;
				say(t.studio.widgetDropped, id);
			} else {
				grabbed = { id, origin: indexOf(id) };
				say(t.studio.widgetPicked, id);
			}
		} else if ((event.key === 'ArrowUp' || event.key === 'ArrowDown') && grabbed?.id === id) {
			event.preventDefault();
			const to = indexOf(id) + (event.key === 'ArrowUp' ? -1 : 1);
			if (move(id, to, () => handles[id])) say(t.studio.widgetMoved, id);
		} else if (event.key === 'Escape' && grabbed?.id === id) {
			event.preventDefault();
			move(id, grabbed.origin, () => handles[id]);
			grabbed = null;
			say(t.studio.widgetCancelled, id);
		}
	}

	function onHandleBlur(id: string) {
		if (!moving && grabbed?.id === id) {
			grabbed = null;
			say(t.studio.widgetDropped, id);
		}
	}

	// ---------------------------------------------------------------- pointer drag (mouse + touch)
	function onPointerDown(event: PointerEvent, id: string) {
		if (event.pointerType === 'mouse' && event.button !== 0) return;
		event.preventDefault();
		(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		(event.currentTarget as HTMLElement).focus({ preventScroll: true });
		grabbed = null;
		drag = { id, pointerId: event.pointerId, startY: event.clientY, offset: 0 };
		say(t.studio.widgetPicked, id);
	}

	function onPointerMove(event: PointerEvent) {
		if (!drag || event.pointerId !== drag.pointerId || !listEl) return;
		event.preventDefault();
		drag.offset = event.clientY - drag.startY;
		const i = indexOf(drag.id);
		const rows = Array.from(listEl.children) as HTMLElement[];
		const row = rows[i];
		if (!row) return;
		const rect = row.getBoundingClientRect(); // includes the drag transform
		const naturalTop = rect.top - drag.offset;
		const center = rect.top + rect.height / 2;
		let target = -1;
		let shift = 0;
		if (drag.offset > 0 && i < rows.length - 1) {
			const next = rows[i + 1].getBoundingClientRect();
			if (center > next.top + next.height / 2) {
				target = i + 1;
				shift = next.bottom - (naturalTop + rect.height);
			}
		} else if (drag.offset < 0 && i > 0) {
			const prev = rows[i - 1].getBoundingClientRect();
			if (center < prev.top + prev.height / 2) {
				target = i - 1;
				shift = prev.top - naturalTop;
			}
		}
		if (target >= 0) {
			const id = drag.id;
			move(id, target, () => handles[id]);
			drag.startY += shift;
			drag.offset = event.clientY - drag.startY;
		}
	}

	function onPointerUp(event: PointerEvent) {
		if (!drag || event.pointerId !== drag.pointerId) return;
		const id = drag.id;
		drag = null;
		say(t.studio.widgetDropped, id);
	}
</script>

{#if items.length === 0}
	<p class="muted small">{t.studio.widgetsNone}</p>
{:else}
	<ol class="widgets" bind:this={listEl} aria-describedby="{uid}-help">
		{#each items as item, i (item.id)}
			{@const label = labels.get(item.id) ?? item}
			<li
				data-id={item.id}
				class:dragging={drag?.id === item.id}
				class:grabbed={grabbed?.id === item.id}
				class:off={!item.enabled}
				style:transform={drag?.id === item.id ? `translateY(${drag.offset}px)` : undefined}
				animate:flip={{ duration: drag || reduceMotion ? 0 : 160 }}
			>
				<button
					type="button"
					class="handle"
					bind:this={handles[item.id]}
					aria-label={fmt(t.studio.widgetHandle, { name: label.name })}
					aria-pressed={grabbed?.id === item.id}
					onkeydown={(e) => onHandleKeydown(e, item.id)}
					onblur={() => onHandleBlur(item.id)}
					onpointerdown={(e) => onPointerDown(e, item.id)}
					onpointermove={onPointerMove}
					onpointerup={onPointerUp}
					onpointercancel={onPointerUp}
				>
					<svg viewBox="0 0 12 18" width="12" height="18" aria-hidden="true">
						{#each [3, 9, 15] as y (y)}
							<circle cx="3" cy={y} r="1.5" />
							<circle cx="9" cy={y} r="1.5" />
						{/each}
					</svg>
				</button>
				<label class="main">
					<input
						type="checkbox"
						checked={item.enabled}
						onchange={(e) => toggle(item.id, e.currentTarget.checked)}
						aria-label={fmt(t.studio.widgetShow, { name: label.name })}
					/>
					<span class="text">
						<span class="name">{label.name}{#if !item.known}<em> ({t.studio.widgetUnknown})</em>{/if}</span>
						{#if label.description}<span class="desc">{label.description}</span>{/if}
					</span>
				</label>
				<span class="order">
					<button
						type="button"
						class="step"
						data-action="up"
						disabled={i === 0}
						onclick={() => moveBy(item.id, -1, 'up')}
						aria-label="{t.common.moveUp}: {label.name}"
					>
						<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"
							><path d="M4 10l4-4 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg
						>
					</button>
					<button
						type="button"
						class="step"
						data-action="down"
						disabled={i === items.length - 1}
						onclick={() => moveBy(item.id, 1, 'down')}
						aria-label="{t.common.moveDown}: {label.name}"
					>
						<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"
							><path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg
						>
					</button>
				</span>
			</li>
		{/each}
	</ol>
{/if}
<p class="hint" id="{uid}-help">{t.studio.widgetsHelp}</p>
<p class="visually-hidden" aria-live="assertive" aria-atomic="true">{announcement}</p>

<style>
	.widgets {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: 0.4rem;
	}
	li {
		position: relative;
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto;
		align-items: center;
		gap: 0.25rem;
		padding: 0.3rem;
		border: 1px solid var(--line);
		border-radius: var(--r-m);
		background: var(--raised);
	}
	li.off {
		background: var(--ground-deep);
	}
	li.off .name {
		color: var(--muted);
	}
	li.dragging,
	li.grabbed {
		z-index: 2;
		border-color: var(--signal);
		box-shadow: 0 10px 24px rgb(0 0 0 / 0.45);
	}
	li.dragging {
		background: var(--raised-hover);
	}
	.handle {
		display: grid;
		place-items: center;
		width: 2.5rem;
		height: 2.75rem;
		border: 0;
		border-radius: var(--r-s);
		background: transparent;
		color: var(--faint);
		fill: currentColor;
		cursor: grab;
		touch-action: none;
	}
	.handle:hover,
	.handle[aria-pressed='true'] {
		color: var(--signal-strong);
		background: var(--signal-soft);
	}
	.dragging .handle {
		cursor: grabbing;
	}
	.main {
		display: flex;
		align-items: center;
		gap: 0.7rem;
		min-height: 2.75rem;
		cursor: pointer;
		min-width: 0;
	}
	.text {
		display: grid;
		min-width: 0;
	}
	.name {
		font-weight: 650;
	}
	.name em {
		font-weight: 400;
		color: var(--muted);
	}
	.desc {
		font-size: 0.8125rem;
		color: var(--muted);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.order {
		display: flex;
		gap: 0.15rem;
	}
	.step {
		display: grid;
		place-items: center;
		width: 2.5rem;
		height: 2.5rem;
		border: 1px solid transparent;
		border-radius: var(--r-s);
		background: transparent;
		color: var(--muted);
		cursor: pointer;
	}
	.step:hover:not(:disabled) {
		background: var(--ground-deep);
		color: var(--text);
	}
	.step:disabled {
		opacity: 0.3;
		cursor: default;
	}
	.hint {
		margin-top: 0.6rem;
		color: var(--muted);
		font-size: var(--fs-small);
	}
</style>
