<script lang="ts">
	interface Props {
		label: string;
		description?: string;
		note?: string;
		checked?: boolean;
		disabled?: boolean;
		onchange?: (checked: boolean) => void;
	}

	let { label, description = '', note = '', checked = $bindable(false), disabled = false, onchange }: Props = $props();
	const id = $props.id();
</script>

<div class="switch-row" class:disabled>
	<label for={id}>
		<span class="label">{label}</span>
		{#if description}<span class="desc" id="{id}-desc">{description}</span>{/if}
		{#if note}<span class="note">{note}</span>{/if}
	</label>
	<input
		{id}
		type="checkbox"
		role="switch"
		bind:checked
		{disabled}
		aria-describedby={description ? `${id}-desc` : undefined}
		onchange={() => onchange?.(checked)}
	/>
</div>

<style>
	.switch-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		padding-block: 0.8rem;
	}
	label {
		display: grid;
		gap: 0.1rem;
		cursor: pointer;
		min-width: 0;
	}
	.label {
		font-weight: 650;
	}
	.desc {
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.note {
		color: var(--signal-strong);
		font-size: var(--fs-small);
	}
	.disabled label {
		cursor: not-allowed;
	}
	.disabled .label {
		color: var(--muted);
	}
</style>
