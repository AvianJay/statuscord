<script lang="ts">
	import { t } from '#lib/i18n/index.js';
</script>

<footer class="site-footer">
	<nav aria-label={t.footer.label} data-sveltekit-reload>
		<a href="/">{t.brand.name}</a>
		<a href="https://github.com/AvianJay/statuscord">{t.footer.github}</a>
		<a href="/docs">{t.footer.api}</a>
		<a href="/privacy">{t.footer.privacy}</a>
		<a href="/legal">{t.footer.legal}</a>
	</nav>
	<span>{t.footer.unaffiliated}</span>
</footer>

<style>
	.site-footer,
	nav {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: center;
		gap: 0.25rem 1rem;
	}
	.site-footer {
		border-top: 1px solid var(--line);
		background: var(--ground-deep);
		padding: 1rem 1rem calc(1.5rem + env(safe-area-inset-bottom));
		color: var(--muted);
		font-size: var(--fs-small);
	}
	a {
		padding-block: 0.375rem;
		color: inherit;
		text-decoration: none;
	}
	a:first-child {
		color: var(--text);
		font-weight: 700;
	}
	a:hover,
	a:focus-visible {
		text-decoration: underline;
	}
</style>
