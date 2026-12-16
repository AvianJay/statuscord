<script lang="ts">
	import { choiceOptions, tokenValueProblem } from '#lib/card.js';
	import { toColorInputValue } from '#lib/color.js';
	import { tokenChoice, tokenLabel } from '#lib/i18n/backend.js';
	import { fmt, t } from '#lib/i18n/index.js';
	import type { ThemeSummary, ThemeToken } from '#lib/types.js';

	interface Props {
		theme: ThemeSummary;
		tokens: Record<string, string>;
	}

	let { theme, tokens = $bindable() }: Props = $props();
	const uid = $props.id();

	let entries = $derived(Object.entries(theme.tokens));

	function valueOf(key: string, token: ThemeToken): string {
		return tokens[key] ?? token.default;
	}

	function set(key: string, token: ThemeToken, value: string) {
		const next = { ...tokens };
		if (value === token.default || value === '') delete next[key];
		else next[key] = value;
		tokens = next;
	}

	function reset(key: string) {
		const next = { ...tokens };
		delete next[key];
		tokens = next;
	}
</script>

{#if entries.length === 0}
	<p class="muted small">{t.studio.tokensNone}</p>
{:else}
	<div class="tokens">
		{#each entries as [key, token] (key)}
			{@const id = `${uid}-${key}`}
			{@const value = valueOf(key, token)}
			{@const overridden = key in tokens}
			{@const problem = overridden ? tokenValueProblem(token, value) : null}
			{@const options = choiceOptions(token).map((option) => ({
				...option,
				label: tokenChoice(token.type === 'font' && option.value === 'rounded' ? 'roundedFont' : option.value, option.label)
			}))}
			{@const label = tokenLabel(key, token.label || key)}
			<div class="token" class:overridden>
				<label for={id}>{label}</label>
				<div class="control">
					{#if token.type === 'color'}
						{@const pickable = toColorInputValue(value)}
						<input
							type="color"
							value={pickable ?? '#000000'}
							disabled={pickable === null}
							oninput={(e) => set(key, token, e.currentTarget.value)}
							aria-label={label}
						/>
						<input
							{id}
							type="text"
							{value}
							spellcheck="false"
							autocomplete="off"
							onchange={(e) => set(key, token, e.currentTarget.value.trim())}
							aria-invalid={problem ? 'true' : undefined}
							aria-describedby="{id}-hint"
						/>
					{:else if options.length}
						<select {id} {value} onchange={(e) => set(key, token, e.currentTarget.value)} aria-describedby="{id}-hint">
							{#each options as option (option.value)}
								<option value={option.value}>{option.label}</option>
							{/each}
							{#if !options.some((o) => o.value === value)}
								<option {value}>{value}</option>
							{/if}
						</select>
					{:else}
						<input
							{id}
							type="text"
							{value}
							spellcheck="false"
							autocomplete="off"
							onchange={(e) => set(key, token, e.currentTarget.value.trim())}
							aria-invalid={problem ? 'true' : undefined}
							aria-describedby="{id}-hint"
						/>
					{/if}
					<button
						type="button"
						class="btn btn-quiet btn-small"
						disabled={!overridden}
						onclick={() => reset(key)}
						aria-label={fmt(t.studio.tokenReset, { label: label })}>↺</button
					>
				</div>
				<p class="hint" id="{id}-hint">
					{#if problem === 'color'}
						<span class="error">{t.studio.tokenInvalidColor}</span>
					{:else if problem === 'length'}
						<span class="error">{fmt(t.studio.tokenInvalidLength, { min: token.min ?? 0, max: token.max ?? 9999 })}</span>
					{:else}
						{fmt(t.studio.tokenDefault, { value: tokenChoice(token.default, token.default) })}
					{/if}
				</p>
			</div>
		{/each}
	</div>
{/if}

<style>
	.tokens {
		display: grid;
		gap: 0.25rem 1.25rem;
	}
	@media (min-width: 36rem) {
		.tokens {
			grid-template-columns: 1fr 1fr;
		}
	}
	.token {
		display: grid;
		gap: 0.3rem;
		padding-block: 0.5rem;
		min-width: 0;
	}
	label {
		font-weight: 650;
		font-size: var(--fs-small);
	}
	.overridden label::after {
		content: '';
		display: inline-block;
		width: 0.45rem;
		height: 0.45rem;
		margin-left: 0.4rem;
		border-radius: 50%;
		background: var(--signal);
		vertical-align: middle;
	}
	.control {
		display: flex;
		gap: 0.4rem;
		align-items: center;
	}
	.control input[type='text'],
	.control select {
		flex: 1;
		min-width: 0;
		font-family: var(--font-code);
		font-size: 0.9rem;
	}
	.hint {
		color: var(--faint);
		font-size: 0.8125rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.error {
		color: var(--danger);
	}
</style>
