<script lang="ts">
	import { loginHref, session } from '#lib/session.svelte.js';
	import { t } from '#lib/i18n/index.js';
	import Lamp from './Lamp.svelte';

	let { next, lead }: { next: string; lead?: string } = $props();
</script>

<section class="landing" aria-labelledby="landing-title">
	{#if session.notice}
		<p class="callout ok" role="status">{session.notice}</p>
	{/if}
	<div class="hero">
		<div class="copy">
			<h1 id="landing-title">{t.landing.title}</h1>
			<p class="lead">{lead ?? t.landing.lead}</p>
		</div>
		<Lamp on={false} />
	</div>
	<ul class="points">
		{#each t.landing.points as point (point)}
			<li>{point}</li>
		{/each}
	</ul>
	<div class="cta">
		<a class="btn btn-primary login" href={loginHref(next)} data-sveltekit-reload>{t.landing.login}</a>
		<p class="muted small">{t.landing.loginNote}</p>
	</div>
</section>

<style>
	.landing {
		display: grid;
		gap: 1.75rem;
		max-width: 44rem;
		padding-block: 2rem 1rem;
	}
	.hero {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 1.5rem;
	}
	.copy {
		display: grid;
		gap: 0.9rem;
	}
	h1 {
		font-size: var(--fs-display);
		font-weight: 800;
		letter-spacing: -0.025em;
		line-height: 1.05;
	}
	.lead {
		font-size: 1.125rem;
		color: var(--muted);
		max-width: 36rem;
	}
	.points {
		margin: 0;
		padding: 0;
		list-style: none;
		display: grid;
		gap: 0.75rem;
	}
	.points li {
		padding-left: 1.4rem;
		position: relative;
		max-width: 38rem;
	}
	.points li::before {
		content: '';
		position: absolute;
		left: 0;
		top: 0.55em;
		width: 0.55rem;
		height: 0.55rem;
		border-radius: 50%;
		border: 2px solid var(--signal);
	}
	.cta {
		display: grid;
		gap: 0.6rem;
		justify-items: start;
	}
	.login {
		min-height: 3.1rem;
		padding-inline: 1.5rem;
		font-size: 1.0625rem;
	}
	@media (max-width: 30rem) {
		.hero :global(.lamp) {
			display: none;
		}
	}
</style>
