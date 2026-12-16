<script lang="ts">
	import { themeName, themeDescription } from '#lib/i18n/backend.js';
	import { t } from '#lib/i18n/index.js';
	import type { ThemeSummary } from '#lib/types.js';

	interface Props {
		themes: ThemeSummary[];
		value: string;
		onselect: (id: string) => void;
	}

	let { themes, value, onselect }: Props = $props();
	const name = $props.id();
</script>

<fieldset class="themes">
	<legend class="visually-hidden">{t.studio.theme}</legend>
	{#each themes as theme (theme.id)}
		<label class="theme" class:selected={theme.id === value}>
			<input
				type="radio"
				{name}
				value={theme.id}
				checked={theme.id === value}
				onchange={() => onselect(theme.id)}
				class="visually-hidden"
			/>
			<span
				class="swatch"
				aria-hidden="true"
				style:--bg={theme.preview.background}
				style:--fg={theme.preview.foreground}
				style:--ac={theme.preview.accent}
			>
				<span class="sw-avatar"></span>
				<span class="sw-lines"><span></span><span></span></span>
				<span class="sw-bar"></span>
			</span>
			<span class="text">
				<span class="name">{themeName(theme.id, theme.name)}</span>
				{#if theme.description}<span class="desc">{themeDescription(theme.id, theme.description)}</span>{/if}
			</span>
		</label>
	{/each}
</fieldset>

<style>
	.themes {
		margin: 0;
		padding: 0;
		border: 0;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(10.5rem, 1fr));
		gap: 0.75rem;
		min-width: 0;
	}
	.theme {
		position: relative;
		display: grid;
		gap: 0.5rem;
		padding: 0.5rem;
		border: 1px solid var(--line);
		border-radius: var(--r-m);
		background: var(--ground-deep);
		cursor: pointer;
	}
	.theme:hover {
		border-color: var(--line-strong);
	}
	.theme.selected {
		border-color: var(--signal);
		box-shadow: 0 0 0 1px var(--signal);
	}
	.theme:has(input:focus-visible) {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}
	.swatch {
		display: grid;
		grid-template-columns: auto 1fr;
		grid-template-rows: 1fr auto;
		gap: 0.4rem 0.5rem;
		height: 4.25rem;
		padding: 0.6rem;
		border-radius: calc(var(--r-m) - 3px);
		background: var(--bg);
		border: 1px solid rgb(255 255 255 / 0.06);
	}
	.sw-avatar {
		width: 1.6rem;
		height: 1.6rem;
		border-radius: 50%;
		background: var(--ac);
	}
	.sw-lines {
		display: grid;
		gap: 0.3rem;
		align-content: center;
	}
	.sw-lines span {
		height: 0.32rem;
		border-radius: 1rem;
		background: var(--fg);
		opacity: 0.85;
	}
	.sw-lines span + span {
		width: 60%;
		opacity: 0.45;
	}
	.sw-bar {
		grid-column: 1 / -1;
		height: 0.3rem;
		width: 45%;
		border-radius: 1rem;
		background: var(--ac);
	}
	.text {
		display: grid;
		gap: 0.1rem;
		padding-inline: 0.15rem;
	}
	.name {
		font-weight: 700;
	}
	.desc {
		font-size: 0.8125rem;
		color: var(--muted);
		line-height: 1.4;
	}
</style>
