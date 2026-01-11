// Admin paneli - Tam fonksiyonel React paneli
function AdminDashboard() {
	const [currentUser, setCurrentUser] = React.useState(null);
	const [loading, setLoading] = React.useState(true);
	const [activeTab, setActiveTab] = React.useState("structure");

	// === İlk giriş tanıtımı (Admin) ===
	const [showIntroPrompt, setShowIntroPrompt] = React.useState(false);
	const [introPromptMode, setIntroPromptMode] = React.useState("first"); // 'first' | 'manual'
	const [showIntro, setShowIntro] = React.useState(false);
	const [introPages, setIntroPages] = React.useState([]);
	const [introIndex, setIntroIndex] = React.useState(0);
	const [introLoading, setIntroLoading] = React.useState(false);
	const [introError, setIntroError] = React.useState(null);
	const introAudioRef = React.useRef(null);
	const [introAudioEnded, setIntroAudioEnded] = React.useState(false);
	const [introSubtitleText, setIntroSubtitleText] = React.useState("");

	const defaultIntroPages = React.useMemo(
		() => [
			{ title: "Programa Hoş Geldiniz", text: "Bu kısa tanıtımda admin panelinin temel bölümlerini göreceksiniz.", image: null, audio: null },
			{ title: "Yapılandırma ve Kullanıcılar", text: "Fakülte/Bölüm, derslik ve kullanıcı yönetimi bu panel üzerinden yapılır.", image: null, audio: null },
			{ title: "Sınav Programı", text: "Planlama ve çakışma kontrolleri için Sınav Programı sekmesini kullanın.", image: null, audio: null },
		],
		[]
	);

	const loadIntroManifest = async () => {
		setIntroLoading(true);
		setIntroError(null);
		try {
			const res = await fetch("/static/onboarding/admin/manifest.json", { cache: "no-store" });
			if (!res.ok) {
				setIntroPages(defaultIntroPages);
				return;
			}
			const data = await res.json();
			const pages = Array.isArray(data?.pages) ? data.pages : null;
			setIntroPages(pages && pages.length ? pages : defaultIntroPages);
		} catch (e) {
			setIntroError("Tanıtım içeriği yüklenemedi.");
			setIntroPages(defaultIntroPages);
		} finally {
			setIntroLoading(false);
		}
	};

	const checkAdminIntroStatus = async () => {
		try {
			const res = await fetch("/api/onboarding/admin-intro", { credentials: "include" });
			if (!res.ok) return;
			const data = await res.json();
			if (data?.show_prompt) {
				setIntroPromptMode("first");
				setShowIntroPrompt(true);
			}
		} catch (e) {}
	};

	const updateAdminIntroStatus = async (action) => {
		try {
			await fetch("/api/onboarding/admin-intro", {
				method: "POST",
				credentials: "include",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ action }),
			});
		} catch (e) {}
	};

	const startIntro = async () => {
		setShowIntroPrompt(false);
		setShowIntro(true);
		setIntroIndex(0);
		setIntroAudioEnded(false);
		await loadIntroManifest();
	};

	const declineIntro = async () => {
		setShowIntroPrompt(false);
		if (introPromptMode === "first") {
			await updateAdminIntroStatus("decline");
		}
	};

	const openIntroPromptManual = () => {
		setIntroPromptMode("manual");
		setShowIntroPrompt(true);
	};

	const finishIntro = async () => {
		try {
			const audioEl = introAudioRef.current;
			if (audioEl) {
				audioEl.pause();
				audioEl.currentTime = 0;
				audioEl.removeAttribute("src");
				audioEl.load();
			}
		} catch (e) {}
		setShowIntro(false);
		await updateAdminIntroStatus("complete");
	};

	React.useEffect(() => {
		if (!showIntro) return;
		setIntroAudioEnded(false);

		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const audioUrl = page.audio;
		const audioEl = introAudioRef.current;
		if (!audioEl) return;

		if (!audioUrl) {
			try {
				audioEl.pause();
				audioEl.currentTime = 0;
				audioEl.removeAttribute("src");
				audioEl.load();
			} catch (e) {}
			return;
		}

		const resolvedUrl = (() => {
			try {
				return new URL(audioUrl, window.location.href).href;
			} catch (e) {
				return audioUrl;
			}
		})();

		try {
			if (audioEl.src !== resolvedUrl) {
				audioEl.src = audioUrl;
				audioEl.load();
			} else {
				audioEl.currentTime = 0;
			}
		} catch (e) {}

		let cancelled = false;
		const tryPlay = async () => {
			if (cancelled) return;
			try {
				await audioEl.play();
			} catch (e) {}
		};

		const onCanPlay = () => {
			tryPlay();
		};
		audioEl.addEventListener("canplay", onCanPlay);
		tryPlay();

		return () => {
			cancelled = true;
			audioEl.removeEventListener("canplay", onCanPlay);
		};
	}, [showIntro, introIndex, introPages, defaultIntroPages]);

	React.useEffect(() => {
		if (!showIntro) {
			setIntroSubtitleText("");
			return;
		}

		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const audioEl = introAudioRef.current;

		const raw = page.subtitles;
		const staticText = typeof page.subtitle === "string" ? page.subtitle : "";
		const hasSubtitlesArray = Array.isArray(raw) && raw.length > 0;

		const normalizeObjectCues = (items) => {
			const cues = [];
			for (const item of items) {
				if (!item || typeof item !== "object") continue;
				const start = Number(item.start ?? item.from ?? item.at);
				if (!Number.isFinite(start)) continue;
				const end = item.end ?? item.to;
				const endNum = end == null ? null : Number(end);
				const text = typeof item.text === "string" ? item.text : "";
				cues.push({ start, end: Number.isFinite(endNum) ? endNum : null, text });
			}
			cues.sort((a, b) => a.start - b.start);
			for (let i = 0; i < cues.length; i++) {
				if (cues[i].end == null && i < cues.length - 1) cues[i].end = cues[i + 1].start;
			}
			return cues;
		};

		const buildEvenCuesFromStrings = (strings, durationSeconds) => {
			const duration = Number(durationSeconds);
			if (!Number.isFinite(duration) || duration <= 0) return null;
			const n = strings.length;
			const slice = duration / n;
			return strings.map((text, i) => ({ start: i * slice, end: i === n - 1 ? null : (i + 1) * slice, text: String(text || "") }));
		};

		const pickTextForTime = (cues, timeSeconds) => {
			if (!cues || !cues.length) return "";
			const t = Number(timeSeconds);
			if (!Number.isFinite(t)) return cues[0].text || "";
			for (let i = cues.length - 1; i >= 0; i--) {
				const c = cues[i];
				if (t >= c.start && (c.end == null || t < c.end)) return c.text || "";
			}
			return "";
		};

		let objectCues = null;
		if (hasSubtitlesArray && typeof raw[0] === "object") {
			objectCues = normalizeObjectCues(raw);
		}
		const stringCues = hasSubtitlesArray && typeof raw[0] === "string" ? raw.map((s) => String(s || "")) : null;

		const applySubtitleFromAudio = (cues) => {
			if (!cues || !cues.length) return;
			const t = audioEl ? audioEl.currentTime : 0;
			setIntroSubtitleText(pickTextForTime(cues, t));
		};

		if (!hasSubtitlesArray) {
			setIntroSubtitleText(staticText);
			return;
		}

		if (!objectCues && !stringCues) {
			setIntroSubtitleText("");
			return;
		}

		if (objectCues && objectCues.length) {
			applySubtitleFromAudio(objectCues);
			if (!audioEl) return;
			const onTime = () => applySubtitleFromAudio(objectCues);
			audioEl.addEventListener("timeupdate", onTime);
			audioEl.addEventListener("seeked", onTime);
			return () => {
				audioEl.removeEventListener("timeupdate", onTime);
				audioEl.removeEventListener("seeked", onTime);
			};
		}

		if (!audioEl) {
			setIntroSubtitleText(stringCues[0] || "");
			return;
		}

		let computed = null;
		const ensureComputed = () => {
			if (computed && computed.length) return computed;
			computed = buildEvenCuesFromStrings(stringCues, audioEl.duration);
			return computed;
		};

		setIntroSubtitleText(stringCues[0] || "");
		const onTime = () => {
			const cues = ensureComputed();
			if (!cues) return;
			applySubtitleFromAudio(cues);
		};

		audioEl.addEventListener("loadedmetadata", onTime);
		audioEl.addEventListener("timeupdate", onTime);
		audioEl.addEventListener("seeked", onTime);
		onTime();
		return () => {
			audioEl.removeEventListener("loadedmetadata", onTime);
			audioEl.removeEventListener("timeupdate", onTime);
			audioEl.removeEventListener("seeked", onTime);
		};
	}, [showIntro, introIndex, introPages, defaultIntroPages]);


	const getInitials = (fullName) => {
		const parts = String(fullName || "")
			.trim()
			.split(/\s+/)
			.filter(Boolean);
		if (parts.length === 0) return "";
		const first = parts[0][0] || "";
		const last = (parts.length > 1 ? parts[parts.length - 1][0] : "") || "";
		return (first + last).toUpperCase();
	};

	// Arama uyumlu normalleştirme (TR/EN I/i farklarını dengeler)
	const normalizeText = (value) =>
		String(value || "")
			.trim()
			.toLocaleLowerCase("tr-TR")
			// Bazı JS küçük harfe çevirme yolları 'i' + birleşik nokta üretebilir; temizle.
			.replace(/\u0307/g, "")
			// Noktasız-ı harfini i'ye katla ki 'NISA' -> 'nisa' eşleşebilsin.
			.replace(/ı/g, "i");

	const ensureToastContainer = () => {
		let container = document.getElementById("toast-container");
		if (container) return container;
		container = document.createElement("div");
		container.id = "toast-container";
		container.className = "toast-container";
		document.body.appendChild(container);
		return container;
	};

	const triggerToast = (variant, title, messageText) => {
		const container = ensureToastContainer();
		const toast = document.createElement("div");
		toast.className = `toast-modern toast-${variant || "success"}`;
		const titleEl = document.createElement("div");
		titleEl.className = "toast-title";
		titleEl.textContent = title || "Başarılı";
		const msgEl = document.createElement("div");
		msgEl.className = "toast-message";
		msgEl.textContent = messageText || "İşlem tamamlandı.";
		toast.appendChild(titleEl);
		toast.appendChild(msgEl);
		container.appendChild(toast);
		// Otomatik kapatma
		setTimeout(() => {
			toast.classList.add("toast-hide");
			setTimeout(() => toast.remove(), 260);
		}, 2400);
	};

	React.useEffect(() => {
		ensureToastContainer();
		window.triggerToast = triggerToast;
		return () => {
			try {
				delete window.triggerToast;
			} catch (_) {}
		};
	}, []);

	const SvgIcon = (name, className = "") => {
		const common = {
			className,
			width: 18,
			height: 18,
			viewBox: "0 0 24 24",
			fill: "none",
			xmlns: "http://www.w3.org/2000/svg",
			"aria-hidden": true,
			focusable: false,
		};
		const stroke = { stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" };
		switch (name) {
			case "search":
				return React.createElement(
					"svg",
					common,
					React.createElement("circle", { ...stroke, cx: 11, cy: 11, r: 7 }),
					React.createElement("path", { ...stroke, d: "M21 21l-4.3-4.3" })
				);
			case "plus":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M12 5v14" }),
					React.createElement("path", { ...stroke, d: "M5 12h14" })
				);
			case "pencil":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M12 20h9" }),
					React.createElement("path", { ...stroke, d: "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" })
				);
			case "trash":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M3 6h18" }),
					React.createElement("path", { ...stroke, d: "M8 6V4h8v2" }),
					React.createElement("path", { ...stroke, d: "M6 6l1 16h10l1-16" })
				);
			case "building":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M4 22V4a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v18" }),
					React.createElement("path", { ...stroke, d: "M9 22v-4h6v4" }),
					React.createElement("path", { ...stroke, d: "M8 6h.01" }),
					React.createElement("path", { ...stroke, d: "M16 6h.01" }),
					React.createElement("path", { ...stroke, d: "M12 6h.01" }),
					React.createElement("path", { ...stroke, d: "M8 10h.01" }),
					React.createElement("path", { ...stroke, d: "M16 10h.01" }),
					React.createElement("path", { ...stroke, d: "M12 10h.01" })
				);
			case "layers":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M12 2l10 6-10 6L2 8l10-6z" }),
					React.createElement("path", { ...stroke, d: "M2 14l10 6 10-6" })
				);
			case "upload":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" }),
					React.createElement("path", { ...stroke, d: "M7 10l5-5 5 5" }),
					React.createElement("path", { ...stroke, d: "M12 5v12" })
				);
			case "userPlus":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" }),
					React.createElement("path", { ...stroke, d: "M8.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" }),
					React.createElement("path", { ...stroke, d: "M20 8v6" }),
					React.createElement("path", { ...stroke, d: "M17 11h6" })
				);
			default:
				return null;
		}
	};
	// Kullanıcı Listeleri
	const [userTables, setUserTables] = React.useState({ officials: [], instructors: [], students: [] });
	const [userSearchTerm, setUserSearchTerm] = React.useState("");
	const [isUserEditMode, setIsUserEditMode] = React.useState(false);
	const [editingUser, setEditingUser] = React.useState(null); // { type, id }
	const [showUserEditModal, setShowUserEditModal] = React.useState(false);
	const [userEditForm, setUserEditForm] = React.useState({ full_name: "", username: "", department_id: "", department_ids: [] });
	// Derslikler
	const [classrooms, setClassrooms] = React.useState([]);
	const [classroomForm, setClassroomForm] = React.useState({
		name: "",
		capacity: "",
		block: "",
		nearby_classrooms: "",
		is_available: true,
	});
	const [editingClassroom, setEditingClassroom] = React.useState(null);
	const [showExamClassroomsModal, setShowExamClassroomsModal] = React.useState(false);
	const [showClassroomImportModal, setShowClassroomImportModal] = React.useState(false);
	const [classroomMetaFileName, setClassroomMetaFileName] = React.useState("");
	const [classroomCapacityFileName, setClassroomCapacityFileName] = React.useState("");
	const metaFileInputRef = React.useRef(null);
	const capacityFileInputRef = React.useRef(null);
	const classListFileInputRef = React.useRef(null);
	const closeClassroomImportModal = () => {
		setShowClassroomImportModal(false);
		setClassroomMetaFileName("");
		setClassroomCapacityFileName("");
		if (metaFileInputRef.current) metaFileInputRef.current.value = "";
		if (capacityFileInputRef.current) capacityFileInputRef.current.value = "";
	};
	// Kullanıcı Listeleri yükle
	const loadUserTables = async () => {
		try {
			const res = await fetch("/api/admin/user-tables", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setUserTables(data);
			}
		} catch (e) {}
	};
	const [message, setMessage] = React.useState(null);
	const messageTimerRef = React.useRef(null);

	// Fakülteler ve Bölümler
	const [faculties, setFaculties] = React.useState([]);
	const [departments, setDepartments] = React.useState([]);
	const [facultyForm, setFacultyForm] = React.useState({ name: "" });
	const [deptForm, setDeptForm] = React.useState({ name: "", faculty_id: "" });
	const [facultySearch, setFacultySearch] = React.useState("");
	const [deptSearch, setDeptSearch] = React.useState("");
	const [isFacultyEditMode, setIsFacultyEditMode] = React.useState(false);
	const [isDeptEditMode, setIsDeptEditMode] = React.useState(false);
	const [editingFaculty, setEditingFaculty] = React.useState(null);
	const [editingDept, setEditingDept] = React.useState(null);
	const [facultyEditName, setFacultyEditName] = React.useState("");
	const [deptEditForm, setDeptEditForm] = React.useState({ name: "", faculty_id: "" });
	const [showFacultyEditModal, setShowFacultyEditModal] = React.useState(false);
	const [showDeptEditModal, setShowDeptEditModal] = React.useState(false);

	// Bölüm Yetkilileri
	const [officials, setOfficials] = React.useState([]);
	const [users, setUsers] = React.useState([]);
	const [officialForm, setOfficialForm] = React.useState({ department_id: "", user_id: "" });

	// Kullanıcı Oluşturma Modalı (sadece Bölüm Yetkilisi oluşturur)
	const [showUserModal, setShowUserModal] = React.useState(false);
	const [userForm, setUserForm] = React.useState({ username: "", password: "", full_name: "", faculty_id: "", department_id: "", role: "bolum_yetkilisi" });

	// Sınav Programı
	const [exams, setExams] = React.useState([]);
	const [filterFacultyId, setFilterFacultyId] = React.useState("");
	const [filterDeptId, setFilterDeptId] = React.useState("");
	const [showScheduleModal, setShowScheduleModal] = React.useState(false);
	const [scheduleForm, setScheduleForm] = React.useState({ start_date: "", end_date: "", exam_type: "donem_sonu" });

	React.useEffect(() => {
		fetch("/api/auth/me", { credentials: "include" })
			.then((res) => {
				if (!res.ok) throw new Error("Not authenticated");
				return res.json();
			})
			.then((data) => {
				if (data.role !== "Admin") {
					alert("Bu sayfaya erisim yetkiniz yok!");
					window.location.href = "/";
					return;
				}
				setCurrentUser(data);
				loadAllData();
				checkAdminIntroStatus();
			})
			.catch(() => {
				window.location.href = "/";
			});
	}, []);

	const renderIntroPromptModal = () => {
		if (!showIntroPrompt) return null;
		return React.createElement(
			"div",
			{ className: "onboarding-overlay", role: "dialog", "aria-modal": true },
			React.createElement("div", { className: "onboarding-backdrop", onClick: declineIntro }),
			React.createElement(
				"div",
				{ className: "onboarding-modal card-modern" },
				React.createElement("h4", { className: "mb-2" }, "Program Tanıtımı"),
				React.createElement(
					"p",
					{ className: "text-muted mb-3" },
					introPromptMode === "first"
						? "İlk girişiniz olduğu için kısa bir tanıtım göstermek ister misiniz?"
						: "Tanıtımı izlemek ister misiniz?"
				),
				React.createElement(
					"div",
					{ className: "d-flex gap-2 justify-content-end" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: declineIntro },
						"Hayır"
					),
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-primary", onClick: startIntro },
						"Evet"
					)
				)
			)
		);
	};

	const renderIntroOverlay = () => {
		if (!showIntro) return null;
		const pages = introPages && introPages.length ? introPages : defaultIntroPages;
		const page = pages[Math.min(introIndex, pages.length - 1)] || {};
		const avatarSrc = page.avatar || "/static/onboarding/admin/avatar.png";
		const subtitleToShow =
			(typeof introSubtitleText === "string" && introSubtitleText.trim() ? introSubtitleText : "") ||
			(page && typeof page.subtitle === "string" ? page.subtitle : "");
		const isFirst = introIndex <= 0;
		const isLast = introIndex >= pages.length - 1;
		const formatStepNumber = (index) => String(index + 1).padStart(2, "0");
		const goToIndex = (targetIndex) => {
			setIntroAudioEnded(false);
			setIntroIndex(() => {
				const safeIndex = Math.max(0, Math.min(pages.length - 1, targetIndex));
				return safeIndex;
			});
		};

		const goPrev = () => {
			setIntroAudioEnded(false);
			setIntroIndex((i) => Math.max(0, i - 1));
		};
		const goNext = () => {
			setIntroAudioEnded(false);
			setIntroIndex((i) => Math.min(pages.length - 1, i + 1));
		};

		return React.createElement(
			"div",
			{ className: "onboarding-overlay", role: "dialog", "aria-modal": true },
			React.createElement("div", { className: "onboarding-backdrop" }),
			React.createElement(
				"div",
				{ className: "onboarding-modal onboarding-modal-wide card-modern" },
				React.createElement(
					"div",
					{ className: "d-flex justify-content-between align-items-start gap-2 mb-2" },
					React.createElement(
						"div",
						null,
						React.createElement("h4", { className: "mb-1" }, page.title || "Tanıtım"),
						React.createElement(
							"div",
							{ className: "text-muted" },
							`${introIndex + 1} / ${pages.length}`
						)
					),
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: finishIntro },
						"Atla"
					)
				),
				introLoading && React.createElement("div", { className: "alert alert-modern alert-info" }, "Yükleniyor..."),
				introError && React.createElement("div", { className: "alert alert-modern alert-warning" }, introError),
				React.createElement(
					"div",
					{ className: "onboarding-body" },
					React.createElement(
						"div",
						{ className: "onboarding-layout" },
						React.createElement(
							"div",
							{ className: "onboarding-nav" },
							React.createElement(
								"div",
								{ className: "onboarding-nav-heading text-muted" },
								"Sayfalar"
							),
							React.createElement(
								"div",
								{ className: "onboarding-nav-list" },
								pages.map((p, idx) =>
									React.createElement(
										"button",
										{
											type: "button",
											key: `intro-nav-${idx}`,
											className: `onboarding-nav-item${idx === introIndex ? " active" : ""}`,
											onClick: () => goToIndex(idx),
										},
										React.createElement(
											"div",
											{ className: "onboarding-nav-item-inner" },
											React.createElement(
												"div",
												{ className: "onboarding-nav-num" },
												`${formatStepNumber(idx)}-`
											),
											React.createElement(
												"div",
												{ className: "onboarding-nav-title" },
												(p && p.title) || "Tanıtım"
											)
										)
									)
								)
							)
						),
						React.createElement(
							"div",
							{ className: "onboarding-content" },
							page.text && React.createElement("p", { className: "mb-3" }, page.text),
							page.image &&
								React.createElement(
									"div",
									{ className: "onboarding-image-wrap" },
									React.createElement("img", {
										className: "onboarding-image",
										src: page.image,
										alt: page.title || "Tanıtım görseli",
										loading: "lazy",
									}),
									React.createElement("img", {
										className: "onboarding-avatar",
										src: avatarSrc,
										alt: "Avatar",
										draggable: false,
										onError: (e) => {
											// avatar.png yoksa UI bozulmasın
											try {
												e.currentTarget.style.display = "none";
											} catch (_) {}
										},
									}),
									subtitleToShow &&
										React.createElement(
											"div",
											{ className: "onboarding-subtitle" },
											subtitleToShow
										)
								)
						)
					)
					,
					React.createElement("audio", {
						ref: introAudioRef,
						className: "onboarding-audio",
						src: page.audio ? page.audio : undefined,
						preload: "auto",
						playsInline: true,
						"aria-hidden": true,
						onPlay: () => setIntroAudioEnded(false),
						onEnded: () => {
						setIntroAudioEnded(true);
						try {
							if (page && page.audio) {
								triggerToast(
									"success",
									"Tanıtım",
									isLast ? "Tanıtım tamamlandı. Çıkış yapmak için bitir butonuna basabilirsiniz." : "Bir sonraki sayfaya geçmek için İleri'ye basabilirsiniz."
								);
							}
						} catch (_) {}
					},
					})
				)
					,
					React.createElement(
					"div",
					{ className: "d-flex justify-content-between align-items-center mt-3 gap-2" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: goPrev, disabled: isFirst },
						"Geri"
					),
					React.createElement(
						"div",
						{ className: "d-flex gap-2" },
						!isLast
							? React.createElement(
								"button",
								{
									className: `btn btn-modern btn-primary onboarding-next-btn${introAudioEnded && page.audio ? " onboarding-next-btn-flash" : ""}`,
									onClick: goNext,
								},
								"İleri"
							)
							: React.createElement(
								"button",
								{
									className: `btn btn-modern btn-success onboarding-finish-btn${introAudioEnded && page.audio ? " onboarding-finish-btn-flash" : ""}`,
									onClick: finishIntro,
								},
								"Bitir"
							)
					)
				)
			)
		);
	};

	// === BÖLÜM YETKİLİLERİ YARDIMCILARI ===
	const loadOfficials = async () => {
		try {
			// Sunucu: /api/admin/department_officials JSON -> { users: [], officials: [] }
			const res = await fetch("/api/admin/department_officials", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setOfficials(data.officials || []);
				setUsers(data.users || []);
			}
		} catch (e) {
			showMessage("Bolum yetkilileri yuklenemedi.");
		}
	};

	// Derslik listesini yükle
	const loadClassrooms = async () => {
		try {
			const res = await fetch("/api/classrooms", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setClassrooms(data || []);
			}
		} catch (e) {
			showMessage("Derslikler yuklenemedi.");
		}
	};

	const handleOfficialSubmit = async (e) => {
		e.preventDefault();
		try {
			const res = await fetch("/api/admin/officials", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(officialForm),
			});
			if (!res.ok) throw new Error();
			showMessage("Bolum yetkilisi atandi.");
			setOfficialForm({ department_id: "", user_id: "" });
			// Atama sonrası hem bolum yetkilileri hem de genel kullanıcı
			// tabloları güncellensin ki "Kullanıcılar" sekmesi sayfa
			// yenilemeden anında güncellensin.
			loadOfficials();
			loadUserTables();
		} catch (e) {
			showMessage("Bolum yetkilisi atanamadi.");
		}
	};

	const loadAllData = async () => {
		try {
			await Promise.all([
				loadFaculties(),
				loadOfficials(),
				loadExamSchedule(),
				loadUserTables(),
				loadClassrooms(),
			]);
			setLoading(false);
		} catch (e) {
			setLoading(false);
		}
	};

	const showMessage = (content, durationMs = 3000) => {
		try {
			if (messageTimerRef.current) {
				clearTimeout(messageTimerRef.current);
				messageTimerRef.current = null;
			}
		} catch (e) {}
		setMessage(content);
		if (durationMs && durationMs > 0) {
			messageTimerRef.current = setTimeout(() => setMessage(null), durationMs);
		}
	};

	// === KULLANICI TABLO DÜZENLEME YARDIMCILARI ===
	const toggleUserEditMode = () => {
		setIsUserEditMode(!isUserEditMode);
	};

	const handleUserDelete = async () => {
		if (!editingUser) return;
		if (!confirm("Bu kullanıcıyı ve ilişkili kayıtları silmek istediğinize emin misiniz?")) return;
		const { type, id } = editingUser;
		let url = "";
		if (type === "official") {
			url = `/api/admin/officials/${id}`;
		} else if (type === "instructor") {
			url = `/api/admin/instructors/${id}`;
		} else if (type === "student") {
			url = `/api/admin/students/${id}`;
		} else {
			return;
		}
		try {
			const res = await fetch(url, {
				method: "DELETE",
				credentials: "include",
			});
			if (!res.ok) {
				showMessage("Kullanıcı silinemedi.");
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Kullanıcı silindi.");
			setShowUserEditModal(false);
			setIsUserEditMode(false);
			setEditingUser(null);
			setUserEditForm({ full_name: "", username: "", department_id: "", department_ids: [] });
			loadUserTables();
		} catch (e) {
			showMessage("Kullanıcı silinemedi.");
		}
	};

	// Yeni Bölüm Yetkilisi oluşturma
	const handleUserCreate = async (e) => {
		e.preventDefault();
		try {
			const payload = {
				username: (userForm.username || "").trim(),
				password: (userForm.password || "").trim(),
				full_name: (userForm.full_name || "").trim(),
				role: userForm.role || "bolum_yetkilisi",
			};
			if (!payload.username || !payload.password || !payload.full_name) {
				showMessage("Tüm alanlar zorunludur.");
				return;
			}
			const res = await fetch("/api/admin/users", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(payload),
			});
			if (!res.ok) {
				let errMsg = "Kullanıcı oluşturulamadı.";
				try {
					const err = await res.json();
					if (err && (err.message || err.error)) {
						errMsg = err.message || err.error;
					}
				} catch (_) {}
				showMessage(errMsg);
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Bölüm yetkilisi oluşturuldu.");
			setUserForm({ username: "", password: "", full_name: "", faculty_id: "", department_id: "", role: "bolum_yetkilisi" });
			setShowUserModal(false);
			// Yeni kullanıcıyı atama listelerinde görebilmek için verileri tazele
			loadOfficials();
			loadUserTables();
		} catch (err) {
			showMessage("Kullanıcı oluşturulamadı.");
		}
	};

	// Sınıf listelerini, kullanıcının bilgisayarından seçtiği .xls dosyalarından içe aktarma
	const handleImportClassLists = async (fileList) => {
		const files = Array.from(fileList || []);
		if (!files.length) return;
		if (!confirm("Seçilen XLS dosyalarını yüklemek istiyor musunuz?")) return;
		try {
			const formData = new FormData();
			files.forEach((file) => {
				formData.append("files", file);
			});
			const res = await fetch("/api/admin/import_class_lists", {
				method: "POST",
				credentials: "include",
				body: formData,
			});
			let msg = "Sınıf listeleri yuklenemedi.";
			if (res.ok) {
				const data = await res.json().catch(() => ({}));
				msg = data.message || msg;
			} else {
				try {
					const err = await res.json();
					if (err && (err.message || err.error)) {
						msg = err.message || err.error;
					}
				} catch (_) {}
			}
			showMessage(msg);
			// Olası yeni ogrenci / bolum / fakulte verileri icin tabloları tazele
			loadFaculties();
			loadUserTables();
		} catch (e) {
			showMessage("Sınıf listeleri yuklenemedi.");
		}
	};

	const openUserEdit = (row, type) => {
		if (!isUserEditMode) return;
		// Mevcut bölüm id'sini, isimden departman listesinde bularak tahmin et
		let deptId = "";
		let deptIds = [];
		if (row.department && departments && departments.length > 0) {
			if (type === "instructor") {
				const deptNames = String(row.department)
					.split(",")
					.map((d) => d.trim())
					.filter(Boolean);
				deptIds = deptNames
					.map((name) => {
						const match = departments.find((d) => (d.department_name || d.name) === name);
						return match ? Number(match.id) : null;
					})
					.filter((id) => id != null);
				deptId = deptIds.length ? deptIds[0] : "";
			} else {
				const dept = departments.find((d) => (d.department_name || d.name) === row.department);
				if (dept) deptId = String(dept.id);
			}
		}
		setEditingUser({ type, id: row.id });
		setUserEditForm({
			full_name: row.full_name || row.username,
			username: row.username || "",
			department_id: deptId,
			department_ids: deptIds,
		});
		setShowUserEditModal(true);
	};

	const toggleInstructorDepartment = (deptId) => {
		const normalizedDeptId = Number(deptId);
		setUserEditForm((prev) => {
			const current = Array.isArray(prev.department_ids) ? prev.department_ids.map((x) => Number(x)) : [];
			const exists = current.includes(normalizedDeptId);
			const next = exists ? current.filter((id) => id !== normalizedDeptId) : [...current, normalizedDeptId];
			return {
				...prev,
				department_ids: next,
				department_id: next.length ? next[0] : "",
			};
		});
	};

	const handleUserUpdateSubmit = async (e) => {
		e.preventDefault();
		if (!editingUser) return;
		const { type, id } = editingUser;
		let url = "";
		if (type === "official") {
			url = `/api/admin/officials/${id}`;
		} else if (type === "instructor") {
			url = `/api/admin/instructors/${id}`;
		} else if (type === "student") {
			url = `/api/admin/students/${id}`;
		} else {
			return;
		}
		try {
			const payload = { ...userEditForm };
			// Öğretim üyeleri birden fazla bölüme bağlı olabilir
			if (type === "instructor") {
				const deptIds = Array.isArray(userEditForm.department_ids) ? userEditForm.department_ids : [];
				if (!deptIds.length) {
					showMessage("Öğretim üyesi için en az 1 bölüm seçmelisiniz.");
					return;
				}
				payload.department_ids = deptIds;
			}
			// Bölüm yetkilileri için backend, kullanıcı adını full_name alanı üzerinden bekliyor
			if (type === "official") {
				// Kullanıcının modaldaki "Ad Soyad" alanında yaptığı değişikliği baz al
				payload.full_name = userEditForm.full_name || userEditForm.username;
			}
			const res = await fetch(url, {
				method: "PUT",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(payload),
			});
			if (!res.ok) {
				throw new Error("Güncellenemedi");
			}
			showMessage("Kullanıcı guncellendi.");
			setShowUserEditModal(false);
			setIsUserEditMode(false);
			setEditingUser(null);
			setUserEditForm({ full_name: "", username: "", department_id: "", department_ids: [] });
			loadUserTables();
		} catch (err) {
			showMessage("Kullanıcı guncellenemedi.");
		}
	};

	const handleLogout = async () => {
		await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
		window.location.href = "/";
	};

	// === FAKÜLTELER VE BÖLÜMLER ===
	const loadFaculties = async () => {
		try {
			const res = await fetch("/api/admin/faculties", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setFaculties(data || []);
			}
			const resD = await fetch("/api/admin/departments", { credentials: "include" });
			if (resD.ok) {
				const dataD = await resD.json();
				setDepartments(dataD || []);
			}
		} catch (e) {
			showMessage("Yapilar yuklenemedi.");
		}
	};

	const handleFacultySubmit = async (e) => {
		e.preventDefault();
		try {
			await fetch("/api/admin/faculties", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(facultyForm),
			});
			showMessage("Fakulte eklendi.");
			triggerToast("success", "Başarılı", "Fakülte eklendi.");
			setFacultyForm({ name: "" });
			loadFaculties();
		} catch (e) {
			showMessage("Hata.");
		}
	};

	const handleDepartmentSubmit = async (e) => {
		e.preventDefault();
		try {
			await fetch("/api/admin/departments", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(deptForm),
			});
			showMessage("Bolum eklendi.");
			triggerToast("success", "Başarılı", "Bölüm eklendi.");
			setDeptForm({ name: "", faculty_id: "" });
			loadFaculties();
		} catch (e) {
			showMessage("Hata.");
		}
	};

	// === FAKÜLTE & BÖLÜM DÜZENLEME YARDIMCILARI ===
	const toggleFacultyEditMode = () => {
		setIsFacultyEditMode(!isFacultyEditMode);
	};

	const toggleDeptEditMode = () => {
		setIsDeptEditMode(!isDeptEditMode);
	};

	const handleFacultyDelete = async () => {
		if (!editingFaculty) return;
		if (!confirm("Bu fakülteyi ve bağlı tüm verileri silmek istediğinize emin misiniz?")) return;
		try {
			const res = await fetch(`/api/admin/faculties/${editingFaculty.id}`, {
				method: "DELETE",
				credentials: "include",
			});
			if (!res.ok) {
				showMessage("Fakülte silinemedi.");
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Fakülte silindi.");
			setShowFacultyEditModal(false);
			setIsFacultyEditMode(false);
			setEditingFaculty(null);
			setFacultyEditName("");
			loadFaculties();
		} catch (e) {
			showMessage("Fakülte silinemedi.");
		}
	};

	const handleFacultyDeleteDirect = async (f) => {
		if (!f) return;
		if (!confirm("Bu fakülteyi ve bağlı tüm verileri silmek istediğinize emin misiniz?")) return;
		try {
			const res = await fetch(`/api/admin/faculties/${f.id}`, {
				method: "DELETE",
				credentials: "include",
			});
			if (!res.ok) {
				showMessage("Fakülte silinemedi.");
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Fakülte silindi.");
			loadFaculties();
		} catch (e) {
			showMessage("Fakülte silinemedi.");
		}
	};

	const handleFacultyRowClick = (f) => {
		if (!isFacultyEditMode) return;
		setEditingFaculty(f);
		setFacultyEditName(f.name);
		setShowFacultyEditModal(true);
	};

	const handleDeptRowClick = (d) => {
		if (!isDeptEditMode) return;
		setEditingDept(d);
		setDeptEditForm({ name: d.department_name || d.name, faculty_id: d.faculty_id });
		setShowDeptEditModal(true);
	};

	const handleFacultyUpdateSubmit = async (e) => {
		e.preventDefault();
		if (!editingFaculty) return;
		try {
			const res = await fetch(`/api/admin/faculties/${editingFaculty.id}`, {
				method: "PUT",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ name: facultyEditName }),
			});
			if (!res.ok) {
				throw new Error("Güncellenemedi");
			}
			showMessage("Fakulte guncellendi.");
			setShowFacultyEditModal(false);
			setIsFacultyEditMode(false);
			setEditingFaculty(null);
			setFacultyEditName("");
			loadFaculties();
		} catch (err) {
			showMessage("Fakulte guncellenemedi.");
		}
	};

	const handleDeptUpdateSubmit = async (e) => {
		e.preventDefault();
		if (!editingDept) return;
		try {
			const res = await fetch(`/api/admin/departments/${editingDept.id}`,
				{
					method: "PUT",
					headers: { "Content-Type": "application/json" },
					credentials: "include",
					body: JSON.stringify({ name: deptEditForm.name, faculty_id: deptEditForm.faculty_id }),
				}
			);
			if (!res.ok) {
				throw new Error("Güncellenemedi");
			}
			showMessage("Bolum guncellendi.");
			setShowDeptEditModal(false);
			setIsDeptEditMode(false);
			setEditingDept(null);
			setDeptEditForm({ name: "", faculty_id: "" });
			loadFaculties();
		} catch (err) {
			showMessage("Bolum guncellenemedi.");
		}
	};

	const handleDeptDelete = async () => {
		if (!editingDept) return;
		if (!confirm("Bu bölümü ve bağlı tüm verileri silmek istediğinize emin misiniz?")) return;
		try {
			const res = await fetch(`/api/admin/departments/${editingDept.id}`, {
				method: "DELETE",
				credentials: "include",
			});
			if (!res.ok) {
				showMessage("Bölüm silinemedi.");
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Bölüm silindi.");
			setShowDeptEditModal(false);
			setIsDeptEditMode(false);
			setEditingDept(null);
			setDeptEditForm({ name: "", faculty_id: "" });
			loadFaculties();
		} catch (e) {
			showMessage("Bölüm silinemedi.");
		}
	};

	const handleDeptDeleteDirect = async (d) => {
		if (!d) return;
		if (!confirm("Bu bölümü ve bağlı tüm verileri silmek istediğinize emin misiniz?")) return;
		try {
			const res = await fetch(`/api/admin/departments/${d.id}`, {
				method: "DELETE",
				credentials: "include",
			});
			if (!res.ok) {
				showMessage("Bölüm silinemedi.");
				return;
			}
			const data = await res.json().catch(() => ({}));
			showMessage(data.message || "Bölüm silindi.");
			loadFaculties();
		} catch (e) {
			showMessage("Bölüm silinemedi.");
		}
	};

	const handleClassroomSubmit = async (e) => {
		e.preventDefault();
		const method = editingClassroom ? "PUT" : "POST";
		const url = editingClassroom ? `/api/classrooms/${editingClassroom.id}` : "/api/classrooms";
		const payload = {
			...classroomForm,
			capacity: parseInt(classroomForm.capacity, 10) || 0,
		};
		try {
			const res = await fetch(url, {
				method,
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(payload),
			});
			if (!res.ok) throw new Error();
			showMessage(editingClassroom ? "Derslik guncellendi." : "Derslik eklendi.");
			setClassroomForm({ name: "", capacity: "", block: "", nearby_classrooms: "", is_available: true });
			setEditingClassroom(null);
			loadClassrooms();
		} catch (e) {
			showMessage(editingClassroom ? "Derslik guncellenemedi." : "Derslik eklenemedi.");
		}
	};

	const handleClassroomEdit = (c) => {
		setEditingClassroom(c);
		setClassroomForm({
			name: c.name,
			capacity: c.capacity != null ? String(c.capacity) : "",
			block: c.block || "",
			nearby_classrooms: c.nearby_classrooms || "",
			is_available: !!c.is_available,
		});
	};

	const handleClassroomDelete = async (id) => {
		if (!confirm("Silmek istediginizden emin misiniz?")) return;
		try {
			await fetch(`/api/classrooms/${id}`, { method: "DELETE", credentials: "include" });
			showMessage("Derslik silindi.");
			loadClassrooms();
		} catch (e) {}
	};

	const uploadClassroomXlsx = async (endpoint, file) => {
		if (!file) {
			showMessage("Lütfen bir XLSX dosyası seçin.");
			return;
		}
		try {
			const formData = new FormData();
			formData.append("file", file);
			const res = await fetch(endpoint, {
				method: "POST",
				credentials: "include",
				body: formData,
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) {
				showMessage(data.message || "Dosya içe aktarılamadı.");
				return;
			}
			showMessage(data.message || "Dosya içe aktarıldı.");
			triggerToast("success", "Başarılı", data.message || "Dosya içe aktarıldı.");
			loadClassrooms();
		} catch (e) {
			showMessage("Dosya içe aktarılamadı.");
		}
	};

	// === SINAV PROGRAMI ===
	const loadExamSchedule = async () => {
		try {
			const res = await fetch("/api/exams/schedule", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setExams(data.exams || []);
			}
		} catch (e) {}
	};

	const handleScheduleClick = () => {
		// Varsayılan tarih aralığını bugün + 14 gün olarak ayarla ve modalı aç
		const today = new Date();
		const end = new Date();
		end.setDate(end.getDate() + 14);
		const formatDate = (d) => d.toISOString().slice(0, 10);
		setScheduleForm({
			start_date: formatDate(today),
			end_date: formatDate(end),
			exam_type: "donem_sonu",
		});
		setShowScheduleModal(true);
	};

	const buildScheduleWarningContent = (warningText, unscheduledDetails) => {
		const details = Array.isArray(unscheduledDetails) ? unscheduledDetails : [];
		return React.createElement(
			"div",
			null,
			React.createElement("div", { className: "fw-semibold mb-1" }, warningText || "Bazı dersler planlanamadı."),
			details.length
				? React.createElement(
					"div",
					null,
					details.map((g, idx) => {
						const issues = Array.isArray(g && g.issues) ? g.issues : [];
						const groupLabel = (g && (g.group || g.name)) || "(Grup)";
						const items = issues
							.map((iss, j) => {
								const courseName = (iss && iss.course) || "(Ders)";
								const msg = (iss && iss.message) || "(Sebep belirtilmedi)";
								return React.createElement("li", { key: `${idx}-${j}` }, `${courseName}: ${msg}`);
							});
						return React.createElement(
							"div",
							{ key: idx, className: "mb-2" },
							React.createElement("div", { className: "fw-semibold" }, groupLabel),
							items.length ? React.createElement("ul", { className: "mb-0 ps-3" }, items) : null
						);
					}),
					null
				)
				: null
		);
	};

	const handleScheduleSubmit = async (e) => {
		if (e && e.preventDefault) e.preventDefault();
		const { start_date, end_date, exam_type } = scheduleForm;
		if (!start_date || !end_date) {
			showMessage("Başlangıç ve bitiş tarihleri zorunludur.");
			return;
		}
		if (!exam_type) {
			showMessage("Lütfen sınav tipini seçin.");
			return;
		}
		try {
			const res = await fetch("/api/admin/schedule", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ start_date, end_date, exam_type }),
			});
			if (res.ok) {
				const data = await res.json();
				if (data.warning) {
					const details = data.unscheduled_details;
					if (Array.isArray(details) && details.length) {
						// Detaylı uyarılar kullanıcı kapatana kadar kalsın.
						showMessage(buildScheduleWarningContent(data.warning, details), 0);
					} else {
						showMessage(data.warning);
					}
				} else {
					showMessage("Planlama tamamlandi.");
				}
				setShowScheduleModal(false);
				loadExamSchedule();
			} else {
				const err = await res.json();
				showMessage("Hata: " + (err.message || err.error || "Bilinmeyen hata"));
			}
		} catch (e) {
			showMessage("Planlama hatasi.");
		}
	};

	if (loading) {
		return React.createElement("div", { className: "loading-modern" }, React.createElement("div", { className: "spinner" }));
	}

	const filterExams = () => {
		let filtered = exams;
		if (filterFacultyId) filtered = filtered.filter((e) => e.faculty_id == filterFacultyId);
		if (filterDeptId) filtered = filtered.filter((e) => e.department_id == filterDeptId);
		return filtered;
	};

	// === SEKME GÖRÜNÜMÜ ===
	const renderTabs = () =>
		React.createElement(
			"div",
			{ className: "nav nav-tabs-modern mb-3" },
			[
				{ key: "structure", label: "Yapı Yönetimi" },
				{ key: "classrooms", label: "Derslikler" },
				{ key: "officials", label: "Bölüm Yetkilileri" },
				{ key: "schedule", label: "Sınav Programı" },
				{ key: "users", label: "Kullanıcı Listeleri" },
			].map((tab) =>
				React.createElement(
					"button",
					{
						key: tab.key,
						className: `nav-link ${activeTab === tab.key ? "active" : ""}`,
						onClick: () => setActiveTab(tab.key),
					},
					tab.label
				)
			)
		);

	// Derslik Yönetimi sekmesi
	const renderClassrooms = () =>
		React.createElement(
			"div",
			{ className: "card-modern" },
			React.createElement(
				"div",
				{ className: "d-flex justify-content-between align-items-center mb-3" },
				React.createElement("h4", { className: "mb-0" }, "Derslik Yönetimi"),
				React.createElement(
					"div",
					{ className: "d-flex gap-2" },
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-secondary",
							onClick: () => setShowClassroomImportModal(true),
						},
						"Derslik Yükle",
					),
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-primary",
							onClick: () => setShowExamClassroomsModal(true),
						},
						"Sınav Yapılabilecek Derslikler",
					),
				),
			),
			React.createElement(
				"form",
				{ className: "form-modern row g-3 mb-3", onSubmit: handleClassroomSubmit },
				React.createElement(
					"div",
					{ className: "col-md-3" },
					React.createElement("input", {
						className: "form-control",
						placeholder: "Derslik Adı",
						value: classroomForm.name,
						onChange: (e) => setClassroomForm({ ...classroomForm, name: e.target.value }),
						required: true,
					}),
				),
				React.createElement(
					"div",
					{ className: "col-md-2" },
					React.createElement("input", {
						type: "number",
						className: "form-control",
						placeholder: "Kapasite",
						value: classroomForm.capacity,
						onChange: (e) => setClassroomForm({ ...classroomForm, capacity: e.target.value }),
					}),
				),
				React.createElement(
					"div",
					{ className: "col-md-3" },
					React.createElement(
						React.Fragment,
						null,
						React.createElement("input", {
							className: "form-control mb-2",
							placeholder: "Blok",
							value: classroomForm.block,
							onChange: (e) => setClassroomForm({ ...classroomForm, block: e.target.value }),
						}),
						React.createElement("input", {
							className: "form-control",
							placeholder: "Yakın Derslikler (virgülle)",
							value: classroomForm.nearby_classrooms,
							onChange: (e) => setClassroomForm({ ...classroomForm, nearby_classrooms: e.target.value }),
						}),
					),
				),
				React.createElement(
					"div",
					{ className: "col-md-2" },
					React.createElement(
						"button",
						{
							type: "button",
							className: `btn btn-modern ${classroomForm.is_available ? "btn-success" : "btn-outline-secondary"} w-100`,
							"aria-pressed": !!classroomForm.is_available,
							onClick: () =>
								setClassroomForm({
									...classroomForm,
									is_available: !classroomForm.is_available,
								}),
						},
						classroomForm.is_available ? "Uygun" : "Uygun Değil",
					),
				),
				React.createElement(
					"div",
					{ className: "col-md-2" },
					React.createElement(
						"button",
						{ type: "submit", className: "btn btn-modern btn-primary w-100" },
						editingClassroom ? "Güncelle" : "Ekle",
					),
				),
			),
			React.createElement(
				"table",
				{ className: "table table-modern" },
				React.createElement(
					"thead",
					null,
					React.createElement(
						"tr",
						null,
						React.createElement("th", null, "Ad"),
						React.createElement("th", null, "Kapasite"),
						React.createElement("th", null, "Uygun"),
						React.createElement("th", null, "Blok"),
						React.createElement("th", null, "Yakın Derslikler"),
						React.createElement("th", null, "İşlemler")
					)
				),
				React.createElement(
					"tbody",
					null,
					classrooms.map((c) =>
						React.createElement(
							"tr",
							{ key: c.id },
							React.createElement("td", null, c.name),
							React.createElement("td", null, c.capacity),
							React.createElement("td", null, c.is_available ? "Evet" : "Hayır"),
							React.createElement("td", null, c.block || "-"),
							React.createElement("td", null, c.nearby_classrooms || "-"),
							React.createElement(
								"td",
								null,
								React.createElement(
									"button",
									{
										className: "btn btn-modern btn-warning me-1",
										onClick: () => handleClassroomEdit(c),
									},
									"Düzenle"
								),
								React.createElement(
									"button",
									{
										className: "btn btn-modern btn-danger",
										onClick: () => handleClassroomDelete(c.id),
									},
									"Sil"
								)
							)
						)
					)
				)
			)
		);

	const renderClassroomImportModal = () => {
		if (!showClassroomImportModal) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: closeClassroomImportModal },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Derslik Yükleme"),
					React.createElement(
						"button",
						{ className: "btn-close-modern", onClick: closeClassroomImportModal },
						"×",
					),
				),
				React.createElement(
					"div",
					{ className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement(
							"div",
							{ className: "mb-2 fw-semibold" },
							"1) Blok + Yakın Derslikler (BLOK, DERSLİK, YAKIN DERSLİK)",
						),
						React.createElement("input", {
							type: "file",
							accept: ".xlsx",
							ref: metaFileInputRef,
							style: { display: "none" },
							onChange: (e) => {
								const f = e.target.files && e.target.files[0];
								setClassroomMetaFileName(f ? f.name : "");
							},
						}),
						React.createElement(
							"div",
							{ className: "d-flex align-items-center gap-2" },
							React.createElement(
								"button",
								{
									type: "button",
									className: "btn btn-modern btn-outline-secondary",
									onClick: () => metaFileInputRef.current && metaFileInputRef.current.click(),
								},
								"Dosya Seç",
							),
							React.createElement(
								"button",
								{
									type: "button",
									className: "btn btn-modern btn-primary",
									onClick: () =>
									uploadClassroomXlsx(
										"/api/admin/classrooms/import_meta",
										metaFileInputRef.current && metaFileInputRef.current.files
											? metaFileInputRef.current.files[0]
											: null,
									),
								},
								"Yükle",
							),
							React.createElement(
								"div",
								{ className: "text-muted" },
								classroomMetaFileName ? classroomMetaFileName : "Seçili dosya yok",
							),
						),
					),
					React.createElement("hr", null),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement(
							"div",
							{ className: "mb-2 fw-semibold" },
							"2) Kapasite (Sınıf/Derslik, Kontenjan)",
						),
						React.createElement("input", {
							type: "file",
							accept: ".xlsx",
							ref: capacityFileInputRef,
							style: { display: "none" },
							onChange: (e) => {
								const f = e.target.files && e.target.files[0];
								setClassroomCapacityFileName(f ? f.name : "");
							},
						}),
						React.createElement(
							"div",
							{ className: "d-flex align-items-center gap-2" },
							React.createElement(
								"button",
								{
									type: "button",
									className: "btn btn-modern btn-outline-secondary",
									onClick: () => capacityFileInputRef.current && capacityFileInputRef.current.click(),
								},
								"Dosya Seç",
							),
							React.createElement(
								"button",
								{
									type: "button",
									className: "btn btn-modern btn-primary",
									onClick: () =>
									uploadClassroomXlsx(
										"/api/admin/classrooms/import_capacity",
										capacityFileInputRef.current && capacityFileInputRef.current.files
											? capacityFileInputRef.current.files[0]
											: null,
									),
								},
								"Yükle",
							),
							React.createElement(
								"div",
								{ className: "text-muted" },
								classroomCapacityFileName ? classroomCapacityFileName : "Seçili dosya yok",
							),
						),
					),
				),
				React.createElement(
					"div",
					{ className: "modal-footer-modern" },
					React.createElement(
						"button",
						{
							type: "button",
							className: "btn btn-modern btn-secondary",
							onClick: closeClassroomImportModal,
						},
						"Kapat",
					),
				),
			),
		);
	};
// Kullanıcı Listeleri sekmesi
const renderUserTables = () => {
	const term = normalizeText(userSearchTerm);
	const filterByTerm = (list) =>
		term
			? list.filter((u) =>
					normalizeText(u.full_name || "").includes(term) ||
					normalizeText(u.username || "").includes(term)
			  )
			: list;

	const filteredOfficials = filterByTerm(userTables.officials || []);
	const filteredInstructors = filterByTerm(userTables.instructors || []);
	const filteredStudents = filterByTerm(userTables.students || []);

	return React.createElement(
		"div",
		{ className: "card-modern" },
		React.createElement(
			"div",
			{ className: "d-flex justify-content-between align-items-center mb-3" },
			React.createElement("h4", { className: "mb-0" }, "Kullanıcı Listeleri"),
			React.createElement(
				"button",
				{
					className: `btn btn-modern btn-outline-secondary${isUserEditMode ? " active" : ""}`,
					onClick: toggleUserEditMode,
					type: "button",
				},
				"Düzenle"
			)
		),
		React.createElement(
			"div",
			{ className: "mb-3" },
			React.createElement("input", {
				type: "text",
				className: "form-control",
				placeholder: "Kullanıcı ara (ad soyad veya kullanıcı adı)",
				value: userSearchTerm,
				onChange: (e) => setUserSearchTerm(e.target.value),
			})
		),
		React.createElement(
			"ul",
			{ className: "nav nav-tabs", role: "tablist" },
			[
				{ key: "officials", label: "Bölüm Yetkilileri" },
				{ key: "instructors", label: "Öğretim Üyeleri" },
				{ key: "students", label: "Öğrenciler" },
			].map((tab, idx) =>
				React.createElement(
					"li",
					{ className: "nav-item", role: "presentation", key: tab.key },
					React.createElement(
						"button",
						{
							className: `nav-link${idx === 0 ? " active" : ""}`,
							id: `${tab.key}-tab`,
							"data-bs-toggle": "tab",
							"data-bs-target": `#${tab.key}`,
							type: "button",
							role: "tab",
						},
						tab.label
					)
				)
			)
		),
		React.createElement(
			"div",
			{ className: "tab-content mt-3" },
			React.createElement(
				"div",
				{ className: "tab-pane fade show active", id: "officials", role: "tabpanel" },
				React.createElement(
					"table",
					{ className: "table table-modern" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "ID"),
							React.createElement("th", null, "Kullanıcı Adı"),
							React.createElement("th", null, "Ad Soyad"),
							React.createElement("th", null, "Bölüm")
						)
					),
					React.createElement(
						"tbody",
						null,
						filteredOfficials.map((row) =>
							React.createElement(
								"tr",
								{
									key: row.id,
									className: isUserEditMode ? "table-row-clickable" : "",
									onClick: () => openUserEdit(row, "official"),
								},
								React.createElement("td", null, row.id),
								React.createElement("td", null, row.username || "-"),
								React.createElement("td", null, row.full_name || row.username),
								React.createElement("td", null, row.department)
							)
						)
					)
				)
			),
			React.createElement(
				"div",
				{ className: "tab-pane fade", id: "instructors", role: "tabpanel" },
				React.createElement(
					"table",
					{ className: "table table-modern" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "ID"),
							React.createElement("th", null, "Kullanıcı Adı"),
							React.createElement("th", null, "Ad Soyad"),
							React.createElement("th", null, "Bölüm")
						)
					),
					React.createElement(
						"tbody",
						null,
						filteredInstructors.map((row) =>
							React.createElement(
								"tr",
								{
									key: row.id,
									className: isUserEditMode ? "table-row-clickable" : "",
									onClick: () => openUserEdit(row, "instructor"),
								},
								React.createElement("td", null, row.id),
								React.createElement("td", null, row.username || "-"),
								React.createElement("td", null, row.full_name),
								React.createElement("td", null, row.department)
							)
						)
					)
				)
			),
			React.createElement(
				"div",
				{ className: "tab-pane fade", id: "students", role: "tabpanel" },
				React.createElement(
					"table",
					{ className: "table table-modern" },
					React.createElement(
						"thead",
						null,
						React.createElement(
							"tr",
							null,
							React.createElement("th", null, "ID"),
							React.createElement("th", null, "Kullanıcı Adı"),
							React.createElement("th", null, "Ad Soyad"),
							React.createElement("th", null, "Bölüm")
						)
					),
					React.createElement(
						"tbody",
						null,
						filteredStudents.map((row) =>
							React.createElement(
								"tr",
								{
									key: row.id,
									className: isUserEditMode ? "table-row-clickable" : "",
									onClick: () => openUserEdit(row, "student"),
								},
								React.createElement("td", null, row.id),
								React.createElement("td", null, row.username || "-"),
								React.createElement("td", null, row.full_name),
								React.createElement("td", null, row.department)
							)
						)
					)
				)
			)
		)
	);
};

	// === KULLANICI MODALI GÖRÜNÜMÜ ===
	const renderUserModal = () => {
		if (!showUserModal) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowUserModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Yeni Bölüm Yetkilisi Oluştur"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowUserModal(false) }, "×")
				),
				React.createElement(
					"form",
					{ onSubmit: handleUserCreate, className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Kullanıcı Adı"),
						React.createElement("input", { type: "text", className: "form-control", value: userForm.username, onChange: (e) => setUserForm({ ...userForm, username: e.target.value }), required: true, autoFocus: true })
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Şifre"),
						React.createElement("input", { type: "password", className: "form-control", value: userForm.password, onChange: (e) => setUserForm({ ...userForm, password: e.target.value }), required: true })
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Ad Soyad"),
						React.createElement("input", { type: "text", className: "form-control", value: userForm.full_name, onChange: (e) => setUserForm({ ...userForm, full_name: e.target.value }), required: true })
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Rol"),
						React.createElement(
							"select",
							{ className: "form-select", value: userForm.role, disabled: true },
							React.createElement("option", { value: "bolum_yetkilisi" }, "Bölüm Yetkilisi")
						)
					),
					React.createElement(
						"div",
						{ className: "modal-footer-modern" },
						React.createElement("button", { type: "button", className: "btn btn-modern btn-secondary", onClick: () => setShowUserModal(false) }, "İptal"),
						React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary" }, "Oluştur")
					)
				)
			)
		);
	};

	// === KULLANICI DÜZENLEME MODALI GÖRÜNÜMÜ ===
	const renderUserEditModal = () => {
		if (!showUserEditModal || !editingUser) return null;
		const isInstructor = editingUser.type === "instructor";
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowUserEditModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Kullanıcı Düzenle"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowUserEditModal(false) }, "×")
				),
				React.createElement(
					"form",
					{ onSubmit: handleUserUpdateSubmit, className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Ad Soyad"),
						React.createElement("input", {
							className: "form-control",
							value: userEditForm.full_name,
							onChange: (e) => setUserEditForm({ ...userEditForm, full_name: e.target.value }),
							required: true,
						})
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, isInstructor ? "Bölümler" : "Bölüm"),
						isInstructor
							? React.createElement(
								"div",
								{ className: "dept-chip-list" },
								departments.map((d) => {
									const selected =
										Array.isArray(userEditForm.department_ids) &&
										userEditForm.department_ids.includes(d.id);
									return React.createElement(
										"button",
										{
											key: d.id,
											type: "button",
											className: `dept-chip ${selected ? "selected" : ""}`,
											"aria-pressed": selected,
											onClick: () => toggleInstructorDepartment(d.id),
										},
										d.department_name || d.name
									);
								})
							)
							: React.createElement(
								"select",
								{
									className: "form-select",
									value: userEditForm.department_id,
									onChange: (e) => setUserEditForm({ ...userEditForm, department_id: e.target.value }),
									required: true,
								},
								React.createElement("option", { value: "" }, "Bölüm Seç"),
								departments.map((d) =>
									React.createElement("option", { key: d.id, value: d.id }, d.department_name || d.name)
								)
							)
					),
					React.createElement(
						"div",
						{ className: "modal-footer-modern" },
						React.createElement("button", { type: "button", className: "btn btn-modern btn-secondary", onClick: () => setShowUserEditModal(false) }, "İptal"),
						React.createElement("button", { type: "button", className: "btn btn-modern btn-danger me-2", onClick: handleUserDelete }, "Sil"),
						React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary" }, "Kaydet")
					)
				)
			)
		);
	};

	// === YAPI GÖRÜNÜMÜ ===
	const renderStructure = () => {
		const qF = normalizeText(facultySearch);
		const qD = normalizeText(deptSearch);
		const filteredFaculties = (faculties || []).filter((f) => normalizeText(f.name).includes(qF));
		const filteredDepartments = (departments || []).filter((d) => {
			const name = d.department_name || d.name;
			return normalizeText(name).includes(qD) || normalizeText(d.faculty_name).includes(qD);
		});
		return React.createElement(
			"div",
			{ className: "card-modern" },
			React.createElement(
				"div",
				{ className: "d-flex justify-content-between align-items-center mb-3" },
				React.createElement("h4", { className: "mb-0" }, "Fakülteler ve Bölümler"),
				React.createElement(
					"div",
					{ className: "d-flex gap-2 flex-wrap" },
					React.createElement("input", {
						type: "file",
						accept: ".xls",
						multiple: true,
						ref: classListFileInputRef,
						style: { display: "none" },
						onChange: (e) => {
							const selected = e.target.files;
							if (selected && selected.length) {
								handleImportClassLists(selected);
							}
							e.target.value = "";
						},
					}),
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-primary btn-with-icon", onClick: () => setShowUserModal(true) },
						React.createElement("span", { className: "btn-icon" }, SvgIcon("userPlus")),
						"Bölüm Yetkilisi Oluştur"
					),
					React.createElement(
						"button",
						{
							className: "btn btn-modern btn-outline-primary btn-with-icon",
							onClick: () =>
								classListFileInputRef.current && classListFileInputRef.current.click(),
						},
						React.createElement("span", { className: "btn-icon" }, SvgIcon("upload")),
						"Sınıf Listelerini Yükle"
					)
				)
			),
			React.createElement(
				"div",
				{ className: "row g-4" },
				React.createElement(
					"div",
					{ className: "col-md-6" },
					React.createElement("h5", null, "Fakülte Ekle"),
					React.createElement(
						"form",
						{ onSubmit: handleFacultySubmit, className: "form-modern mb-3" },
						React.createElement(
							"div",
							{ className: "field-modern mb-2" },
							React.createElement("span", { className: "field-icon" }, SvgIcon("building")),
							React.createElement("input", { className: "form-control form-control-modern", placeholder: "Fakülte Adı", value: facultyForm.name, onChange: (e) => setFacultyForm({ name: e.target.value }), required: true })
						),
						React.createElement(
							"div",
							{ className: "d-flex gap-2" },
							React.createElement(
								"button",
								{ type: "submit", className: "btn btn-modern btn-primary btn-with-icon" },
								React.createElement("span", { className: "btn-icon" }, SvgIcon("plus")),
								"Ekle"
							),
							React.createElement(
								"button",
								{ type: "button", className: `btn btn-modern btn-outline-secondary btn-with-icon${isFacultyEditMode ? " active" : ""}`, onClick: toggleFacultyEditMode },
								React.createElement("span", { className: "btn-icon" }, SvgIcon("pencil")),
								"Düzenle"
							)
						)
					),
					React.createElement(
						"div",
						{ className: "field-modern mb-3" },
						React.createElement("span", { className: "field-icon" }, SvgIcon("search")),
						React.createElement("input", {
							className: "form-control form-control-modern",
							placeholder: "Fakülte ara...",
							value: facultySearch,
							onChange: (e) => setFacultySearch(e.target.value),
						})
					),
					React.createElement(
						"div",
						{ className: "list-modern" },
						React.createElement(
							"div",
							{ className: "list-header" },
							React.createElement("div", { className: "list-header-title" }, "Fakülte"),
							React.createElement("div", { className: "list-header-title" }, isFacultyEditMode ? "İşlemler" : "")
						),
						React.createElement(
							"div",
							{ className: "list-body" },
							filteredFaculties.map((f) =>
								React.createElement(
									"div",
									{
										key: f.id,
										className: "list-row" + (isFacultyEditMode ? " is-clickable" : ""),
										onClick: isFacultyEditMode ? () => handleFacultyRowClick(f) : undefined,
									},
									React.createElement(
										"div",
										{ className: "list-row-main" },
										React.createElement("div", { className: "list-title" }, f.name)
									),
									React.createElement(
										"div",
										{ className: "list-actions" },
										isFacultyEditMode
											? React.createElement(
												React.Fragment,
												null,
												React.createElement(
													"button",
													{
														type: "button",
														className: "icon-btn icon-btn-edit",
														onClick: (e) => {
															e.stopPropagation();
															handleFacultyRowClick(f);
														},
														"aria-label": "Düzenle",
													},
													SvgIcon("pencil")
												),
												React.createElement(
													"button",
													{
														type: "button",
														className: "icon-btn icon-btn-delete",
														onClick: (e) => {
															e.stopPropagation();
															handleFacultyDeleteDirect(f);
														},
														"aria-label": "Sil",
													},
													SvgIcon("trash")
												)
											)
											: null
									)
								)
							)
						)
					)
				),
				React.createElement(
					"div",
					{ className: "col-md-6" },
					React.createElement("h5", null, "Bölüm Ekle"),
					React.createElement(
						"form",
						{ onSubmit: handleDepartmentSubmit, className: "form-modern mb-3" },
						React.createElement(
							"div",
							{ className: "field-modern mb-2" },
							React.createElement("span", { className: "field-icon" }, SvgIcon("layers")),
							React.createElement("input", { className: "form-control form-control-modern", placeholder: "Bölüm Adı", value: deptForm.name, onChange: (e) => setDeptForm({ ...deptForm, name: e.target.value }), required: true })
						),
						React.createElement(
							"div",
							{ className: "field-modern mb-2" },
							React.createElement("span", { className: "field-icon" }, SvgIcon("building")),
							React.createElement(
								"select",
								{ className: "form-select form-control-modern", value: deptForm.faculty_id, onChange: (e) => setDeptForm({ ...deptForm, faculty_id: e.target.value }), required: true },
								React.createElement("option", { value: "" }, "Fakülte Seç"),
								faculties.map((f) => React.createElement("option", { key: f.id, value: f.id }, f.name))
							)
						),
						React.createElement(
							"div",
							{ className: "d-flex gap-2 flex-wrap" },
							React.createElement(
								"button",
								{ type: "submit", className: "btn btn-modern btn-primary btn-with-icon" },
								React.createElement("span", { className: "btn-icon" }, SvgIcon("plus")),
								"Ekle"
							),
							React.createElement(
								"button",
								{ type: "button", className: `btn btn-modern btn-outline-secondary btn-with-icon${isDeptEditMode ? " active" : ""}`, onClick: toggleDeptEditMode },
								React.createElement("span", { className: "btn-icon" }, SvgIcon("pencil")),
								"Düzenle"
							)
						)
					),
					React.createElement(
						"div",
						{ className: "field-modern mb-3" },
						React.createElement("span", { className: "field-icon" }, SvgIcon("search")),
						React.createElement("input", {
							className: "form-control form-control-modern",
							placeholder: "Bölüm veya fakülte ara...",
							value: deptSearch,
							onChange: (e) => setDeptSearch(e.target.value),
						})
					),
					React.createElement(
						"div",
						{ className: "list-modern" },
						React.createElement(
							"div",
							{ className: "list-header" },
							React.createElement("div", { className: "list-header-title" }, "Bölüm"),
							React.createElement("div", { className: "list-header-title" }, isDeptEditMode ? "İşlemler" : "")
						),
						React.createElement(
							"div",
							{ className: "list-body" },
							filteredDepartments.map((d) =>
								React.createElement(
									"div",
									{
										key: d.id,
										className: "list-row" + (isDeptEditMode ? " is-clickable" : ""),
										onClick: isDeptEditMode ? () => handleDeptRowClick(d) : undefined,
									},
									React.createElement(
										"div",
										{ className: "list-row-main" },
										React.createElement("div", { className: "list-title" }, d.department_name),
										React.createElement(
											"div",
											{ className: "list-subtitle" },
											React.createElement("span", { className: "badge-modern" }, d.faculty_name)
										)
									),
									React.createElement(
										"div",
										{ className: "list-actions" },
										isDeptEditMode
											? React.createElement(
												React.Fragment,
												null,
												React.createElement(
													"button",
													{
														type: "button",
														className: "icon-btn icon-btn-edit",
														onClick: (e) => {
															e.stopPropagation();
															handleDeptRowClick(d);
														},
														"aria-label": "Düzenle",
													},
													SvgIcon("pencil")
												),
												React.createElement(
													"button",
													{
														type: "button",
														className: "icon-btn icon-btn-delete",
														onClick: (e) => {
															e.stopPropagation();
															handleDeptDeleteDirect(d);
														},
														"aria-label": "Sil",
													},
													SvgIcon("trash")
												)
											)
											: null
									)
								)
							)
						)
					)
				)
			)
		);
	};

	// === FAKÜLTE DÜZENLEME MODALI GÖRÜNÜMÜ ===
	const renderFacultyEditModal = () => {
		if (!showFacultyEditModal || !editingFaculty) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowFacultyEditModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Fakülte Düzenle"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowFacultyEditModal(false) }, "×")
				),
				React.createElement(
					"form",
					{ onSubmit: handleFacultyUpdateSubmit, className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Fakülte Adı"),
						React.createElement("input", { className: "form-control", value: facultyEditName, onChange: (e) => setFacultyEditName(e.target.value), required: true })
					),
					React.createElement(
						"div",
						{ className: "modal-footer-modern" },
						React.createElement("button", { type: "button", className: "btn btn-modern btn-secondary", onClick: () => setShowFacultyEditModal(false) }, "İptal"),
						React.createElement("button", { type: "button", className: "btn btn-modern btn-danger me-2", onClick: handleFacultyDelete }, "Sil"),
						React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary" }, "Kaydet")
					)
				)
			)
		);
	};

	// === BÖLÜM DÜZENLEME MODALI GÖRÜNÜMÜ ===
	const renderDeptEditModal = () => {
		if (!showDeptEditModal || !editingDept) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowDeptEditModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Bölüm Düzenle"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowDeptEditModal(false) }, "×")
				),
				React.createElement(
					"form",
					{ onSubmit: handleDeptUpdateSubmit, className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Bölüm Adı"),
						React.createElement("input", { className: "form-control", value: deptEditForm.name, onChange: (e) => setDeptEditForm({ ...deptEditForm, name: e.target.value }), required: true })
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Fakülte"),
						React.createElement(
							"div",
							{ className: "btn-group flex-wrap", role: "group" },
							faculties.map((f) =>
								React.createElement(
									"button",
									{
										key: f.id,
										type: "button",
										className:
											"btn btn-modern btn-sm me-2 mb-2 " +
											(String(deptEditForm.faculty_id) === String(f.id) ? "btn-primary" : "btn-outline-primary"),
										onClick: () => setDeptEditForm({ ...deptEditForm, faculty_id: f.id }),
									},
									f.name
								)
							)
						)
					),
					React.createElement(
						"div",
						{ className: "modal-footer-modern" },
						React.createElement("button", { type: "button", className: "btn btn-modern btn-secondary", onClick: () => setShowDeptEditModal(false) }, "İptal"),
						React.createElement("button", { type: "button", className: "btn btn-modern btn-danger me-2", onClick: handleDeptDelete }, "Sil"),
						React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary" }, "Kaydet")
					)
				)
			)
		);
	};

	// === YETKİLİLER GÖRÜNÜMÜ ===
	const renderOfficials = () =>
		React.createElement(
			"div",
			{ className: "card-modern" },
			React.createElement("h4", null, "Bölüm Yetkilisi Atama"),
			React.createElement(
				"form",
				{ className: "form-modern row g-3 mb-3", onSubmit: handleOfficialSubmit },
				React.createElement(
					"div",
					{ className: "col-md-4" },
					React.createElement(
						"select",
						{ className: "form-select", value: officialForm.department_id, onChange: (e) => setOfficialForm({ ...officialForm, department_id: e.target.value }), required: true },
						React.createElement("option", { value: "" }, "Bölüm Seç"),
						departments.map((d) => React.createElement("option", { key: d.id, value: d.id }, d.department_name || d.name))
					)
				),
				React.createElement(
					"div",
					{ className: "col-md-4" },
					React.createElement(
						"select",
						{ className: "form-select", value: officialForm.user_id, onChange: (e) => setOfficialForm({ ...officialForm, user_id: e.target.value }), required: true },
						React.createElement("option", { value: "" }, "Kullanıcı Seç"),
						users.map((u) => React.createElement("option", { key: u.id, value: u.id }, u.full_name || u.username))
					)
				),
				React.createElement("div", { className: "col-md-4" }, React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary w-100" }, "Ata"))
			),
			React.createElement(
				"table",
				{ className: "table table-modern" },
				React.createElement(
					"thead",
					null,
					React.createElement("tr", null, React.createElement("th", null, "Bölüm"), React.createElement("th", null, "Fakülte"), React.createElement("th", null, "Yetkili"))
				),
				React.createElement(
					"tbody",
					null,
					officials.map((o) => React.createElement("tr", { key: o.id }, React.createElement("td", null, o.name), React.createElement("td", null, o.faculty_name), React.createElement("td", null, o.user_name || "-")))
				)
			)
		);

	// Yardımcı: tabloyu CSV olarak indir
	const exportTableToCSV = (tableId, filename) => {
		const table = document.getElementById(tableId);
		if (!table) return;
		// UTF-8 BOM ekleyerek Excel'in Türkçe karakterleri doğru algılamasını sağla
		let csv = "\uFEFF";
		for (const row of table.rows) {
			const cells = Array.from(row.cells).map((cell) => '"' + (cell.innerText || "").replace(/"/g, '""') + '"');
			csv += cells.join(";") + "\r\n";
		}
		const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = filename;
		link.click();
	};

	// Yardımcı: sınav programını XLSX olarak indir (geniş sütunlar)
	const exportAdminScheduleToXLSX = () => {
		const table = document.getElementById("admin-schedule-table");
		if (!table) return;
		if (!window.XLSX || !XLSX.utils || !XLSX.writeFile) {
			alert("Excel kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}
		const wb = XLSX.utils.book_new();
		const ws = XLSX.utils.table_to_sheet(table, { raw: true });
		// Sütun genişliklerini ayarla (Tarih, Saat, Ders, Öğretim Üyesi, Derslikler, Bölüm)
		ws["!cols"] = [
			{ wch: 12 },
			{ wch: 18 },
			{ wch: 30 },
			{ wch: 30 },
			{ wch: 25 },
			{ wch: 25 },
		];
		XLSX.utils.book_append_sheet(wb, ws, "Sinav Programi");
		XLSX.writeFile(wb, "sinav_programi_admin.xlsx");
	};

	// Yardımcı: Türkçe karakter destekli doc
	const createDocWithTurkishFont = async (JsPDFCtor) => {
		const doc = new JsPDFCtor("p", "pt", "a4");
		try {
			// Not: jsPDF font kaydı doc-bazlıdır. Bu yüzden her yeni doc için addFileToVFS/addFont çağrılmalı.
			if (!window.__pdfTurkishFontBase64) {
				const res = await fetch("/static/fonts/Poppins-Regular.ttf");
				if (res.ok) {
					const buf = await res.arrayBuffer();
					const bytes = new Uint8Array(buf);
					let binary = "";
					for (let i = 0; i < bytes.length; i++) {
						binary += String.fromCharCode(bytes[i]);
					}
					window.__pdfTurkishFontBase64 = btoa(binary);
				} else {
					console.warn("Poppins-Regular.ttf bulunamadı, varsayılan font kullanılacak.");
				}
			}
			if (window.__pdfTurkishFontBase64) {
				doc.addFileToVFS("Poppins-Regular.ttf", window.__pdfTurkishFontBase64);
				doc.addFont("Poppins-Regular.ttf", "Poppins", "normal");
				doc.setFont("Poppins", "normal");
			}
		} catch (e) {
			console.error("PDF font yükleme hatası", e);
		}
		return doc;
	};

	// PDF olarak sınav programını indir (Türkçe karakter destekli)
	const downloadAdminSchedulePDF = async () => {
		const table = document.getElementById("admin-schedule-table");
		if (!table) return;

		const JsPDFCtor =
			(window.jspdf && window.jspdf.jsPDF) ||
			window.jsPDF ||
			null;
		if (!JsPDFCtor) {
			alert("PDF kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}

		// Filtreye göre başlık
		let pdfTitle = "Tüm Fakülteler Sınav Programı";
		if (filterDeptId) {
			const dept = departments.find((d) => String(d.id) === String(filterDeptId));
			const deptName = dept ? (dept.department_name || dept.name) : "";
			if (deptName) pdfTitle = `${deptName} Bölümü Sınav Programı`;
		} else if (filterFacultyId) {
			const fac = faculties.find((f) => String(f.id) === String(filterFacultyId));
			const facName = fac ? fac.name : "";
			if (facName) pdfTitle = `${facName} Sınav Programı`;
		}

		// DepartmentHeadDashboard içindeki yardımcıyı tekrar kullan
		const doc = await createDocWithTurkishFont(JsPDFCtor);
		doc.setFontSize(14);
		doc.text(pdfTitle, 40, 40);
		if (typeof doc.autoTable !== "function") {
			alert("PDF tablo eklentisi (autoTable) yüklenemedi.");
			return;
		}
		const head = [[]];
		const body = [];
		const thead = table.tHead;
		if (thead && thead.rows.length > 0) {
			const hCells = Array.from(thead.rows[0].cells).map((cell) => cell.innerText || "");
			head[0] = hCells;
		}
		for (const row of table.tBodies[0].rows) {
			const rowData = Array.from(row.cells).map((cell) => cell.innerText || "");
			body.push(rowData);
		}
		doc.autoTable({
			head,
			body,
			startY: 60,
			styles: { font: "Poppins", fontStyle: "normal" },
			headStyles: { font: "Poppins", fontStyle: "normal" },
			bodyStyles: { font: "Poppins", fontStyle: "normal" },
		});
		doc.save("sinav_programi_admin.pdf");
	};

	// === SINAV PROGRAMI GÖRÜNÜMÜ ===
	const renderSchedule = () => {
		// Seçilen fakülteye göre bölüm listesini daralt
		const filteredDepartments = filterFacultyId
			? departments.filter((d) => String(d.faculty_id) === String(filterFacultyId))
			: departments;

		return React.createElement(
			"div",
			{ className: "card-modern" },
			React.createElement("h4", null, "Sınav Programı"),
			React.createElement(
				"div",
				{ className: "d-flex flex-wrap gap-2 mb-3" },
				React.createElement("button", { className: "btn btn-modern btn-primary", onClick: handleScheduleClick }, "Otomatik Planlama Başlat"),
				React.createElement(
					"button",
					{
						className: "btn btn-modern btn-outline-primary",
						onClick: exportAdminScheduleToXLSX,
					},
					"Excel'e Aktar"
				),
				React.createElement(
					"button",
					{
						className: "btn btn-modern btn-outline-secondary",
						onClick: downloadAdminSchedulePDF,
					},
					"PDF İndir"
				)
			),
			React.createElement(
				"div",
				{ className: "row g-3 mb-3" },
				React.createElement(
					"div",
					{ className: "col-md-3" },
					React.createElement(
						"select",
						{
							className: "form-select",
							value: filterFacultyId,
							onChange: (e) => {
								const val = e.target.value;
								setFilterFacultyId(val);
								// Fakülte değişince bölüm filtresini sıfırla
								setFilterDeptId("");
							},
						},
						React.createElement("option", { value: "" }, "Tüm Fakülteler"),
						faculties.map((f) => React.createElement("option", { key: f.id, value: f.id }, f.name))
					)
				),
				React.createElement(
					"div",
					{ className: "col-md-3" },
					React.createElement(
						"select",
						{ className: "form-select", value: filterDeptId, onChange: (e) => setFilterDeptId(e.target.value) },
						React.createElement("option", { value: "" }, "Tüm Bölümler"),
						filteredDepartments.map((d) =>
							React.createElement(
								"option",
								{ key: d.id, value: d.id },
								d.department_name || d.name
							)
						)
					)
				)
			),
			React.createElement(
				"table",
				{ className: "table table-modern", id: "admin-schedule-table" },
				React.createElement(
					"thead",
					null,
					React.createElement("tr", null, React.createElement("th", null, "Tarih"), React.createElement("th", null, "Saat"), React.createElement("th", null, "Ders"), React.createElement("th", null, "Öğretim Üyesi"), React.createElement("th", null, "Derslikler"), React.createElement("th", null, "Bölüm"))
				),
				React.createElement(
					"tbody",
					null,
					filterExams().map((e) =>
						React.createElement(
							"tr",
							{ key: e.id },
							React.createElement("td", null, e.exam_date),
							React.createElement("td", null, `${e.start_time} - ${e.end_time}`),
							React.createElement("td", null, e.course_name),
							React.createElement("td", null, e.instructor_name),
							React.createElement("td", null, e.classroom_names || "-"),
							React.createElement("td", null, e.department_name)
						)
					)
				)
			)
		);
	};

	// === SINAV PLANLAMA MODALI GÖRÜNÜMÜ ===
	const renderScheduleModal = () => {
		if (!showScheduleModal) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowScheduleModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Sınav Planlama"),
					React.createElement(
						"button",
						{ className: "btn-close-modern", onClick: () => setShowScheduleModal(false) },
						"×"
					)
				),
				React.createElement(
					"form",
					{ onSubmit: handleScheduleSubmit, className: "modal-body-modern" },
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Sınav Tipi"),
						React.createElement(
							"select",
							{
								className: "form-select",
								value: scheduleForm.exam_type,
								onChange: (e) => setScheduleForm({ ...scheduleForm, exam_type: e.target.value }),
								required: true,
							},
							React.createElement("option", { value: "donem_sonu" }, "Dönem Sonu"),
							React.createElement("option", { value: "ara_sinav" }, "Ara Sınav")
						)
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Başlangıç Tarihi"),
						React.createElement("input", {
							type: "date",
							className: "form-control",
							value: scheduleForm.start_date,
							onChange: (e) => setScheduleForm({ ...scheduleForm, start_date: e.target.value }),
							required: true,
						})
					),
					React.createElement(
						"div",
						{ className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Bitiş Tarihi"),
						React.createElement("input", {
							type: "date",
							className: "form-control",
							value: scheduleForm.end_date,
							onChange: (e) => setScheduleForm({ ...scheduleForm, end_date: e.target.value }),
							required: true,
						})
					),
					React.createElement(
						"div",
						{ className: "modal-footer-modern" },
						React.createElement(
							"button",
							{ type: "button", className: "btn btn-modern btn-secondary", onClick: () => setShowScheduleModal(false) },
							"İptal"
						),
						React.createElement(
							"button",
							{ type: "submit", className: "btn btn-modern btn-primary" },
							"Planlamayı Başlat"
						),
					),
				),
			),
		);
	};

	// === SINAV DERSLİKLERİ MODALI GÖRÜNÜMÜ ===
	const renderExamClassroomsModal = () => {
		if (!showExamClassroomsModal) return null;
		const examClassrooms = classrooms.filter((c) => c.is_available);
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowExamClassroomsModal(false) },
			React.createElement(
				"div",
				{ className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Sınav Yapılabilecek Derslikler"),
					React.createElement(
						"button",
						{ className: "btn-close-modern", onClick: () => setShowExamClassroomsModal(false) },
						"×"
					)
				),
				React.createElement(
					"div",
					{ className: "modal-body-modern" },
					React.createElement(
						"table",
						{ className: "table table-modern" },
						React.createElement(
							"thead",
							null,
							React.createElement(
								"tr",
								null,
								React.createElement("th", null, "Ad"),
								React.createElement("th", null, "Kapasite"),
								React.createElement("th", null, "Blok"),
								React.createElement("th", null, "Yakın Derslikler")
							)
						),
						React.createElement(
							"tbody",
							null,
							examClassrooms.length === 0
								? React.createElement(
									"tr",
									null,
									React.createElement(
										"td",
										{ colSpan: 4, className: "text-center" },
										"Sınav yapılabilecek derslik bulunamadı."
									)
								)
								: examClassrooms.map((c) =>
										React.createElement(
											"tr",
											{ key: c.id },
											React.createElement("td", null, c.name),
											React.createElement("td", null, c.capacity),
											React.createElement("td", null, c.block || "-"),
											React.createElement("td", null, c.nearby_classrooms || "-")
										)
								)
						)
					)
				),
				React.createElement(
					"div",
					{ className: "modal-footer-modern" },
					React.createElement(
						"button",
						{ className: "btn btn-modern btn-secondary", onClick: () => setShowExamClassroomsModal(false) },
						"Kapat"
					)
				)
			)
		);
	};

	return React.createElement(
		"div",
		{ className: "admin-dashboard" },
		React.createElement(
			"header",
			{ className: "dashboard-header" },
			React.createElement("h2", null, "Admin Paneli"),
			React.createElement(
				"div",
				{ className: "user-info-header" },
				React.createElement(
					"div",
					{ className: "user-chip" },
					React.createElement(
						"div",
						{ className: "user-avatar", title: currentUser?.full_name },
						getInitials(currentUser?.full_name)
					),
					React.createElement("span", { className: "me-3" }, `Hoş geldiniz, ${currentUser?.full_name || ""}`)
				),
				React.createElement(
					"button",
					{
						type: "button",
						className: "help-btn",
						onClick: openIntroPromptManual,
						title: "Program tanıtımı",
						"aria-label": "Program tanıtımı",
					},
					"?"
				),
				React.createElement("button", { onClick: handleLogout, className: "btn btn-modern btn-secondary" }, "Çıkış")
			)
		),
		React.createElement(
			"div",
			{ className: "dashboard-content" },
			message &&
				React.createElement(
					"div",
					{
						className: "alert alert-modern alert-info d-flex justify-content-between align-items-start gap-2",
						role: "alert",
					},
					React.createElement("div", { className: "flex-grow-1" }, message),
					React.createElement("button", {
						type: "button",
						className: "btn-close",
						"aria-label": "Kapat",
						onClick: () => setMessage(null),
					})
				),
			renderTabs(),
			activeTab === "structure" && renderStructure(),
			activeTab === "classrooms" && renderClassrooms(),
			activeTab === "officials" && renderOfficials(),
			activeTab === "schedule" && renderSchedule(),
			activeTab === "users" && renderUserTables()
		),
		renderUserModal(),
		renderUserEditModal(),
		renderClassroomImportModal(),
		renderScheduleModal(),
		renderExamClassroomsModal(),
		renderFacultyEditModal(),
		renderDeptEditModal(),
		renderIntroPromptModal(),
		renderIntroOverlay()
	);
}

const adminRoot = document.getElementById("root");
if (adminRoot) {
	const adminApp = ReactDOM.createRoot(adminRoot);
	adminApp.render(React.createElement(AdminDashboard));
}
