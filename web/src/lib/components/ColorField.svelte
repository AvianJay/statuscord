<script lang="ts">
	import { hexToInt, intToHex } from '#lib/color.js';
	import { fmt, t } from '#lib/i18n/index.js';

	interface Props {
		label: string;
		value: number | null;
		fallback?: string;
	}

	let { label, value = $bindable(), fallback = '#ffb547' }: Props = $props();
	const id = $props.id();

	// Remember the last picked colour so unticking and re-ticking restores it.
	let remembered = $state(value);
	let enabled = $derived(value !== null);
	let hex = $derived(intToHex(value ?? remembered, fallback));

	function toggle(event: Event) {
		const on = (event.currentTarget as HTMLInputElement).checked;
		value = on ? (remembered ?? hexToInt(fallback)) : null;
	}

	function pick(event: Event) {
		const n = hexToInt((event.currentTarget as HTMLInputElement).value);
		if (n !== null) {
			value = n;
			remembered = n;
		}
	}
</script>

<div class="color-field">
	<input
		type="color"
		value={hex}
		disabled={!enabled}
		oninput={pick}
		aria-label={fmt(t.profile.colorValue, { label })}
		id="{id}-picker"
	/>
	<div class="text">
		<span class="label">{label}</span>
		<label class="use">
			<input type="checkbox" checked={enabled} onchange={toggle} />
			<span>{t.profile.useColor}</span>
		</label>
	</div>
	<code class="value" aria-hidden="true">{enabled ? hex : '—'}</code>
</div>

<style>
	.color-field {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto;
		align-items: center;
		gap: 0.85rem;
		padding-block: 0.6rem;
	}
	.text {
		display: grid;
		gap: 0.15rem;
	}
	.label {
		font-weight: 650;
	}
	.use {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		color: var(--muted);
		font-size: var(--fs-small);
		cursor: pointer;
	}
	.value {
		color: var(--muted);
		font-size: var(--fs-small);
	}
</style>
