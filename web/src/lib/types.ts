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
	family: string;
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
