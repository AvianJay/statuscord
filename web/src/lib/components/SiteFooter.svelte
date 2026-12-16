<script lang="ts">
	import { t } from '#lib/i18n/index.js';
</script>

<footer class="site-footer">
	<div class="inner">
		<p><strong>{t.footer.unaffiliated}</strong></p>
		<p>{t.footer.privacy} {t.footer.license}</p>
		<p><a href="/docs" data-sveltekit-reload>{t.nav.docs}</a></p>
	</div>
</footer>

<style>
	.site-footer {
		border-top: 1px solid var(--line);
		background: var(--ground-deep);
		padding-bottom: env(safe-area-inset-bottom);
	}
	.inner {
		width: min(100% - 2rem, 72rem);
		margin-inline: auto;
		padding-block: 1.5rem 2rem;
		display: grid;
		gap: 0.35rem;
		color: var(--muted);
		font-size: var(--fs-small);
	}
	strong {
		color: var(--text);
		font-weight: 650;
	}
</style>
