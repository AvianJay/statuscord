// Shapes of the dashboard API (`/api/me`). Keep in sync with src/statuscord/api/me.py and
// src/statuscord/models/settings.py.

export interface Visibility {
	status: boolean;
	platforms: boolean;
	custom_status: boolean;
	activities: boolean;
	activity_details: boolean;
	activity_timestamps: boolean;
	spotify: boolean;
	hidden_application_ids: string[];
	hidden_activity_names: string[];
	avatar_decoration: boolean;
	banner: boolean;
	nameplate: boolean;
	profile_effect: boolean;
	profile_frame: boolean;
	primary_guild: boolean;
	badges: boolean;
	bio: boolean;
	pronouns: boolean;
	links: boolean;
	kv: boolean;
}

export type VisibilityFlag = {
	[K in keyof Visibility]: Visibility[K] extends boolean ? K : never;
}[keyof Visibility];

export interface ProfileLink {
	label: string;
	url: string;
}

export interface ProfileOverrides {
	display_name: string | null;
	bio: string | null;
	pronouns: string | null;
	accent_color: number | null;
	theme_primary_color: number | null;
	theme_accent_color: number | null;
	links: ProfileLink[];
	declared_badges: string[];
	show_account_age_badge: boolean;
}

export interface CardConfig {
	theme: string;
	layout: string;
	widgets: string[];
	transparent: boolean;
	tokens: Record<string, string>;
	adaptive_spotify: boolean;
}

export interface Links {
	profile: string;
	profile_by_id: string;
	embed: string;
	card_svg: string;
	card_png: string;
	badge_svg: string;
	api: string;
	api_snapshot: string;
	component_embed: string;
	socket: string;
}

export interface DeclarableBadge {
	id: string;
	name: string;
	family: string | null;
	icon_url: string | null;
}

export type TokenType = 'color' | 'length' | 'font' | 'choice';

export type TokenChoice = string | { value: string; label?: string };

export interface ThemeToken {
	type: TokenType;
	default: string;
	label: string;
	choices?: TokenChoice[];
	min?: number;
	max?: number;
}

export interface ThemeSummary {
	id: string;
	name: string;
	description: string;
	preview: { background: string; foreground: string; accent: string };
	tokens: Record<string, ThemeToken>;
	supports_transparent: boolean;
	layouts: string[];
}

export interface WidgetInfo {
	id: string;
	name: string;
	description: string;
}

export interface MeUser {
	id: string;
	username: string;
	display_name: string;
	avatar_url: string | null;
}

export interface Me {
	profile_import: DiscordImport | null;
	component_layout: ComponentLayout;
	user: MeUser;
	public: boolean;
	consented_at: string | null;
	/** Version of the publication notice the user acknowledged (null: never). */
	consent_version?: string | null;
	/** Version of the publication notice currently shown, e.g. "2026-12-16". */
	current_consent_version?: string;
	slug: string | null;
	visibility: Visibility;
	profile: ProfileOverrides;
	card: CardConfig;
	api_key_prefix: string | null;
	presence_observed: boolean;
	home_guild_invite: string | null;
	auto_join_available: boolean;
	links: Links;
	declarable_badges: DeclarableBadge[];
	themes: ThemeSummary[];
	widgets_available: WidgetInfo[];
	png_enabled: boolean;
	csrf_token: string;
}

export type PreviewFormat = 'html' | 'svg';

export interface DiscordImport {
	version: 1 | 2;
	user_id: string;
	profile?: { id?: string; bio?: string; pronouns?: string; accent_color?: number; theme_colors?: number[] };
	[field: string]: unknown;
}

export interface ComponentLayout {
	version: 1;
	modules: string[];
	avatar: boolean;
	accent_color: number | null;
	max_badges: number;
	max_activities: number;
	badges: string[] | null;
	activities: string[] | null;
	markdown: string;
	profile_links: boolean;
	links: { label: string; url: string; emoji: string | null }[];
	connection_icons_only: boolean;
	overflow_menu: boolean;
}

export interface EmbedLink {
	label?: string;
	url: string;
	emoji?: { name: string; id?: string; animated?: boolean };
}

export interface EmbedMenu {
	type: 25;
	groups: { components: EmbedLink[] }[];
}

export type EmbedBlock =
	| { type: 12; items: { media: { url: string } }[] }
	| { type: 9; components: { content: string }[]; accessory: { media: { url: string } } }
	| { type: 10; content: string }
	| { type: 1; components: (({ type: 2 } & EmbedLink) | EmbedMenu)[] };

export interface ComponentPreview {
	layout: ComponentLayout;
	pending_tag: boolean;
	payload: { component: { accent_color?: number; components: EmbedBlock[] } } | null;
	budget: { bytes: number; components: number; media: number; text: number; omitted: string[]; reduced: string[] };
	badges: WidgetInfo[];
	activities: WidgetInfo[];
}
