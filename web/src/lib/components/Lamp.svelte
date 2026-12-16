<script lang="ts">
	import { t } from '#lib/i18n/index.js';

	let { on }: { on: boolean } = $props();
</script>

<!-- Indicator lamp for the publication state: dark glass when off, warm amber when on. -->
<div class="lamp" class:on aria-hidden="true">
	<div class="bezel">
		<div class="glass"></div>
	</div>
	<span class="caption">{on ? t.publication.lampOn : t.publication.lampOff}</span>
</div>

<style>
	.lamp {
		display: grid;
		justify-items: center;
		gap: 0.5rem;
		flex: none;
	}
	.bezel {
		width: 4.75rem;
		height: 4.75rem;
		padding: 0.45rem;
		border-radius: 50%;
		background: linear-gradient(160deg, #2d4a56, #0b161b);
		box-shadow:
			inset 0 1px 0 rgb(255 255 255 / 0.08),
			0 0 0 1px #0a1418;
	}
	.glass {
		width: 100%;
		height: 100%;
		border-radius: 50%;
		background: radial-gradient(circle at 38% 32%, #3a4c52 0%, #1d2a2f 45%, #11191c 100%);
		box-shadow: inset 0 2px 6px rgb(0 0 0 / 0.6);
		transition:
			background 700ms var(--ease),
			box-shadow 700ms var(--ease);
	}
	.on .glass {
		background: radial-gradient(circle at 38% 32%, #fff1cf 0%, #ffc46a 30%, #ff9a1f 70%, #c96a00 100%);
		box-shadow:
			inset 0 -3px 8px rgb(150 70 0 / 0.55),
			0 0 18px 4px rgb(255 170 60 / 0.45),
			0 0 48px 10px rgb(255 160 40 / 0.18);
	}
	.caption {
		font-size: 0.75rem;
		font-weight: 750;
		letter-spacing: 0.04em;
		color: var(--faint);
		transition: color 700ms var(--ease);
	}
	.on .caption {
		color: var(--signal-strong);
	}
</style>
