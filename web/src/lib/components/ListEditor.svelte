<script lang="ts">
	import { fmt, t } from '#lib/i18n/index.js';

	interface Props {
		label: string;
		help?: string;
		placeholder?: string;
		items: string[];
		max: number;
		maxLength?: number;
		inputmode?: 'text' | 'numeric';
		/** Return an error message for an invalid entry, or null. */
		validate?: (value: string) => string | null;
		disabled?: boolean;
	}

	let {
		label,
		help = '',
		placeholder = '',
		items = $bindable(),
		max,
		maxLength = 128,
		inputmode = 'text',
		validate,
		disabled = false
	}: Props = $props();

	const id = $props.id();
	let value = $state('');
	let error = $state('');

	function add() {
		const entry = value.trim();
		if (!entry) return;
		const problem = validate?.(entry) ?? null;
		if (problem) {
			error = problem;
			return;
		}
		if (items.includes(entry)) {
			error = t.visibility.listDuplicate;
			return;
		}
		if (items.length >= max) {
			error = fmt(t.visibility.listMax, { max });
			return;
		}
		items = [...items, entry];
		value = '';
		error = '';
	}

	function remove(index: number) {
		items = items.filter((_, i) => i !== index);
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key === 'Enter') {
			event.preventDefault();
			add();
		}
	}
</script>

<div class="list-editor field" role="group" aria-labelledby="{id}-label">
	<span class="field-label" id="{id}-label">{label}</span>
	{#if help}<p class="hint" id="{id}-help">{help}</p>{/if}
	{#if items.length}
		<ul class="chips" aria-label={label}>
			{#each items as item, i (item)}
				<li>
					<span class="chip-text">{item}</span>
					<button
						type="button"
						class="chip-remove"
						onclick={() => remove(i)}
						{disabled}
						aria-label="{t.common.remove} {item}">×</button
					>
				</li>
			{/each}
		</ul>
	{:else}
		<p class="hint empty">{t.visibility.listEmpty}</p>
	{/if}
	<div class="adder">
		<input
			id="{id}-input"
			type="text"
			{inputmode}
			{placeholder}
			maxlength={maxLength}
			bind:value
			{onkeydown}
			oninput={() => (error = '')}
			aria-label="{label}: {placeholder}"
			aria-describedby={[help ? `${id}-help` : '', error ? `${id}-err` : ''].filter(Boolean).join(' ') || undefined}
			aria-invalid={error ? 'true' : undefined}
			disabled={disabled || items.length >= max}
			autocomplete="off"
			spellcheck="false"
		/>
		<button type="button" class="btn" onclick={add} disabled={disabled || !value.trim() || items.length >= max}>
			{t.common.add}
		</button>
	</div>
	{#if error}<p class="error" id="{id}-err" role="alert">{error}</p>{/if}
</div>

<style>
	.list-editor {
		padding-block: 0.8rem;
	}
	.chips {
		list-style: none;
		margin: 0.25rem 0 0;
		padding: 0;
		display: flex;
		flex-wrap: wrap;
		gap: 0.4rem;
	}
	.chips li {
		display: inline-flex;
		align-items: center;
		gap: 0.15rem;
		max-width: 100%;
		padding: 0.15rem 0.2rem 0.15rem 0.7rem;
		border: 1px solid var(--line-strong);
		border-radius: 999px;
		background: var(--raised);
		font-size: var(--fs-small);
	}
	.chip-text {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.chip-remove {
		display: inline-grid;
		place-items: center;
		width: 1.9rem;
		height: 1.9rem;
		border: 0;
		border-radius: 50%;
		background: transparent;
		color: var(--muted);
		font-size: 1.15rem;
		line-height: 1;
		cursor: pointer;
	}
	.chip-remove:hover {
		background: var(--raised-hover);
		color: var(--text);
	}
	.adder {
		display: flex;
		gap: 0.5rem;
		margin-top: 0.25rem;
	}
	.adder input {
		flex: 1;
		min-width: 0;
	}
	.empty {
		font-style: italic;
	}
</style>
