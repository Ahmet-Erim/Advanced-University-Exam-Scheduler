// Bölüm Başkanı paneli - Tam fonksiyonel React paneli
function DepartmentHeadDashboard() {
	const [currentUser, setCurrentUser] = React.useState(null);
	const [loading, setLoading] = React.useState(true);
	const [activeTab, setActiveTab] = React.useState("courses");
	const [message, setMessage] = React.useState(null);
	const classListInputRef = React.useRef(null);
	const [isImportingClassLists, setIsImportingClassLists] = React.useState(false);

	// === İlk giriş tanıtımı (Bölüm Yetkilisi) ===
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
	const [introTime, setIntroTime] = React.useState(0);

	const defaultIntroPages = React.useMemo(
		() => [
			{ title: "Programa Hoş Geldiniz", text: "Bu kısa tanıtımda Bölüm Yetkilisi panelinin temel bölümlerini göreceksiniz.", image: null, audio: null },
			{ title: "Dersler", text: "Dersler sekmesinden bölümünüzdeki dersleri ve sınav ayarlarını yönetebilirsiniz.", image: null, audio: null },
			{ title: "Kullanıcılar", text: "Kullanıcılar sekmesinde öğretim üyesi/öğrenci işlemlerini yapabilirsiniz.", image: null, audio: null },
			{ title: "Sınav Programı", text: "Sınav Programı sekmesinde bölümünüzün takvimini takip edebilirsiniz.", image: null, audio: null },
		],
		[]
	);

	// Toast bildirimleri (dashboard.css içindeki .toast-* stilleri ile uyumlu)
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
		titleEl.textContent = title || "Bilgi";
		const msgEl = document.createElement("div");
		msgEl.className = "toast-message";
		msgEl.textContent = messageText || "";
		toast.appendChild(titleEl);
		toast.appendChild(msgEl);
		container.appendChild(toast);
		setTimeout(() => {
			toast.classList.add("toast-hide");
			setTimeout(() => toast.remove(), 260);
		}, 2400);
	};

	const loadIntroManifest = async () => {
		setIntroLoading(true);
		setIntroError(null);
		try {
			const res = await fetch("/static/onboarding/department_head/manifest.json", { cache: "no-store" });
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

	const checkDeptHeadIntroStatus = async () => {
		try {
			const res = await fetch("/api/onboarding/department-head-intro", { credentials: "include" });
			if (!res.ok) return;
			const data = await res.json();
			if (data?.show_prompt) {
				setIntroPromptMode("first");
				setShowIntroPrompt(true);
			}
		} catch (e) {}
	};

	const updateDeptHeadIntroStatus = async (action) => {
		try {
			await fetch("/api/onboarding/department-head-intro", {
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
			await updateDeptHeadIntroStatus("decline");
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
		await updateDeptHeadIntroStatus("complete");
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
			setIntroTime(0);
			return;
		}
		const audioEl = introAudioRef.current;
		if (!audioEl) return;
		const onTime = () => {
			try {
				setIntroTime(Number(audioEl.currentTime) || 0);
			} catch (e) {
				setIntroTime(0);
			}
		};
		onTime();
		audioEl.addEventListener("timeupdate", onTime);
		audioEl.addEventListener("seeked", onTime);
		audioEl.addEventListener("loadedmetadata", onTime);
		return () => {
			audioEl.removeEventListener("timeupdate", onTime);
			audioEl.removeEventListener("seeked", onTime);
			audioEl.removeEventListener("loadedmetadata", onTime);
		};
	}, [showIntro, introIndex]);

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
			if (!cues || !cues.length) return;
			setIntroSubtitleText(pickTextForTime(cues, audioEl.currentTime));
		};
		audioEl.addEventListener("timeupdate", onTime);
		audioEl.addEventListener("loadedmetadata", onTime);
		audioEl.addEventListener("seeked", onTime);
		return () => {
			audioEl.removeEventListener("timeupdate", onTime);
			audioEl.removeEventListener("loadedmetadata", onTime);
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

	const SvgIcon = (name) => {
		const common = {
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
			case "book":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M4 19a2 2 0 0 0 2 2h14" }),
					React.createElement("path", { ...stroke, d: "M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2V5z" })
				);
			case "user":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" }),
					React.createElement("path", { ...stroke, d: "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z" })
				);
			case "clock":
				return React.createElement(
					"svg",
					common,
					React.createElement("circle", { ...stroke, cx: 12, cy: 12, r: 9 }),
					React.createElement("path", { ...stroke, d: "M12 7v6l4 2" })
				);
			case "tag":
				return React.createElement(
					"svg",
					common,
					React.createElement("path", { ...stroke, d: "M20.59 13.41 12 22l-8-8V2h12l4.59 4.59a2 2 0 0 1 0 2.82z" }),
					React.createElement("path", { ...stroke, d: "M7 7h.01" })
				);
			default:
				return null;
		}
	};

	// Dersler
	const [courses, setCourses] = React.useState([]);
	const [classrooms, setClassrooms] = React.useState([]);
	const [instructors, setInstructors] = React.useState([]);
	const [courseForm, setCourseForm] = React.useState({ name: "", instructor_id: "", exam_duration: "60", manual_exam_duration: "", exam_type: "yazili", exam_exists: true, special_notes: "" });
	const [editingCourse, setEditingCourse] = React.useState(null);
	const [showCourseStudentsModal, setShowCourseStudentsModal] = React.useState(false);
	const [selectedCourseForStudents, setSelectedCourseForStudents] = React.useState(null);
	const [courseEnrolledStudents, setCourseEnrolledStudents] = React.useState(null); // null = yükleniyor / henüz çekilmedi
	const [courseEnrolledStudentsError, setCourseEnrolledStudentsError] = React.useState(null);
	const [showAssignRoomModal, setShowAssignRoomModal] = React.useState(false);
	const [assignRoomCourse, setAssignRoomCourse] = React.useState(null);
	const [assignRoomType, setAssignRoomType] = React.useState("None"); // None, Lab, Dean, Other
	const [assignRoomName, setAssignRoomName] = React.useState("");

	// Öğretim Üyeleri ve Öğrenciler
	const [instructorsList, setInstructorsList] = React.useState([]);
	const [allInstructorsList, setAllInstructorsList] = React.useState([]);
	const [availableUsers, setAvailableUsers] = React.useState([]);
	const [instructorForm, setInstructorForm] = React.useState({ user_id: "", full_name: "" });
	const [newUserForm, setNewUserForm] = React.useState({ username: "", password: "", full_name: "", role: "ogretim_uyesi" });
	const [studentsList, setStudentsList] = React.useState([]);
	const [enrollmentStudents, setEnrollmentStudents] = React.useState([]);
	const [enrollmentCourses, setEnrollmentCourses] = React.useState([]);
	const [facultyOtherCourses, setFacultyOtherCourses] = React.useState([]);
	const [studentCourseMap, setStudentCourseMap] = React.useState({});
	const [selectedStudent, setSelectedStudent] = React.useState(null);
	const [showUserModal, setShowUserModal] = React.useState(false);
	const [isEditingUser, setIsEditingUser] = React.useState(false);
	const [editingUserMeta, setEditingUserMeta] = React.useState(null); // { user_id, type: 'ogretim_uyesi'|'ogrenci' }
	const excelUserInputRef = React.useRef(null);
	const [isImportingUsers, setIsImportingUsers] = React.useState(false);
	const [userSearchTerm, setUserSearchTerm] = React.useState("");
	const [enrollmentSearchTerm, setEnrollmentSearchTerm] = React.useState("");

	// Uygunluklar
	const [availabilities, setAvailabilities] = React.useState([]);
	const [selectedInstructor, setSelectedInstructor] = React.useState(null);
	const [availForm, setAvailForm] = React.useState({ instructor_id: "", day_of_week: "Pazartesi", start_time: "09:00", end_time: "11:00" });

	// Sınav Programı
	const [exams, setExams] = React.useState([]);
	const [showExamModal, setShowExamModal] = React.useState(false);
	const [examDetail, setExamDetail] = React.useState(null);
	const [examDetailLoading, setExamDetailLoading] = React.useState(false);
	const [pendingInvigilators, setPendingInvigilators] = React.useState([]);
	const [showPendingInvigilatorsModal, setShowPendingInvigilatorsModal] = React.useState(false);
	const [pendingInvigilatorEdits, setPendingInvigilatorEdits] = React.useState({});
	const [savingInvigilators, setSavingInvigilators] = React.useState(false);

	// Ek gözetmen talepleri
	const [additionalInvigilatorRequests, setAdditionalInvigilatorRequests] = React.useState([]);
	const [showAdditionalInvigilatorRequestsModal, setShowAdditionalInvigilatorRequestsModal] = React.useState(false);
	const [additionalInvigilatorRequestsLoading, setAdditionalInvigilatorRequestsLoading] = React.useState(false);
	const [additionalAssignSelection, setAdditionalAssignSelection] = React.useState({}); // { [request_id]: instructor_id }
	const [additionalVirtualName, setAdditionalVirtualName] = React.useState({}); // { [request_id]: string }

	// Bileşeni başlat
	React.useEffect(() => {
		fetch("/api/auth/me", { credentials: "include" })
			.then((res) => {
				if (!res.ok) throw new Error("Not authenticated");
				return res.json();
			})
			.then((data) => {
				if (data.role !== "Bölüm Başkanı") {
					alert("Bu sayfaya erisim yetkiniz yok!");
					window.location.href = "/";
					return;
				}
				setCurrentUser(data);
				loadAllData();
				checkDeptHeadIntroStatus();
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
		const resolveTimedImage = (p, tSeconds) => {
			const fallback = p && p.image ? p.image : null;
			const raw = p && Array.isArray(p.images) ? p.images : null;
			if (!raw || raw.length === 0) return fallback;
			const entries = raw
				.map((it) => {
					if (!it || typeof it !== "object") return null;
					const start = Number(it.start ?? it.at ?? 0);
					const src = it.src || it.image;
					if (!src || !Number.isFinite(start)) return null;
					return { start, src: String(src) };
				})
				.filter(Boolean)
				.sort((a, b) => a.start - b.start);
			if (!entries.length) return fallback;
			const t = Number(tSeconds);
			let chosen = entries[0].src;
			for (const e of entries) {
				if (Number.isFinite(t) && t >= e.start) chosen = e.src;
			}
			return chosen || fallback;
		};
		const pageImage = resolveTimedImage(page, introTime);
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
							pageImage &&
								React.createElement(
									"div",
									{ className: "onboarding-image-wrap" },
									React.createElement("img", {
										className: "onboarding-image",
										src: pageImage,
										alt: page.title || "Tanıtım görseli",
										loading: "lazy",
									}),
									React.createElement("img", {
										className: "onboarding-avatar",
										src: avatarSrc,
										alt: "Avatar",
										draggable: false,
										onError: (e) => {
											try {
												e.currentTarget.style.display = "none";
											} catch (_) {}
										},
									}),
									subtitleToShow &&
										React.createElement("div", { className: "onboarding-subtitle" }, subtitleToShow)
								)
						)
					),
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
				),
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

	// Yardımcı fonksiyonlar
	const showMessage = (text) => {
		setMessage(text);
	};

	const handleLogout = async () => {
		await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
		window.location.href = "/";
	};

	const loadCourses = async () => {
		try {
			const res = await fetch("/api/bolum/courses", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setCourses(data.courses || []);
				setInstructors(data.instructors || []);
			}
		} catch (e) { showMessage("Dersler yuklenemedi."); }
	};

	const loadClassrooms = async () => {
		try {
			const res = await fetch("/api/classrooms", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setClassrooms(data || []);
			}
		} catch (e) {}
	};

	const loadInstructors = async () => {
		try {
			const res = await fetch("/api/bolum/users-list", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setInstructorsList(data.instructors || []);
				setAllInstructorsList(data.all_instructors || []);
				setInstructors(data.instructors || []);
				setStudentsList(data.students || []);
				setEnrollmentStudents(data.students || []);
				setEnrollmentCourses(data.courses || []);
				setFacultyOtherCourses(data.faculty_other_courses || []);
				setStudentCourseMap(data.student_course_map || {});
			}
		} catch (e) { showMessage("Kullanıcı listesi yuklenemedi."); }
	};

	const loadAllData = async () => {
		try {
			await Promise.all([ loadCourses(), loadInstructors(), loadExamSchedule(), loadPendingInvigilators(), loadAdditionalInvigilatorRequests(), loadClassrooms() ]);
			setLoading(false);
		} catch (e) { setLoading(false); }
	};

	const loadAdditionalInvigilatorRequests = async () => {
		setAdditionalInvigilatorRequestsLoading(true);
		try {
			const res = await fetch("/api/bolum/additional-invigilator-requests", { credentials: "include" });
			const data = await res.json().catch(() => ({}));
			if (res.ok) {
				setAdditionalInvigilatorRequests(data.requests || []);
			} else {
				setAdditionalInvigilatorRequests([]);
				showMessage(data?.message || "Ek gözetmen talepleri yüklenemedi.");
			}
		} catch (e) {
			setAdditionalInvigilatorRequests([]);
		} finally {
			setAdditionalInvigilatorRequestsLoading(false);
		}
	};

	const assignAdditionalInvigilator = async (requestId) => {
		const instructorId = additionalAssignSelection[requestId];
		if (!instructorId) {
			showMessage("Lütfen bir öğretim üyesi seçin.");
			return;
		}
		try {
			const res = await fetch(`/api/bolum/additional-invigilator-requests/${requestId}/assign`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ instructor_id: instructorId }),
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) throw new Error(data?.message || "Atama başarısız");
			showMessage(data?.message || "Gözetmen atandı.");
			// Atama sonrası hem talepleri hem de sınav programını güncelle
			await Promise.all([loadAdditionalInvigilatorRequests(), loadExamSchedule()]);
		} catch (e) {
			showMessage(e?.message || "Gözetmen atanamadı.");
		}
	};

	const createVirtualAndAssignAdditionalInvigilator = async (requestId) => {
		const name = (additionalVirtualName[requestId] || "").trim();
		if (!name) {
			showMessage("Lütfen sanal öğretim üyesi adını girin.");
			return;
		}
		try {
			const res = await fetch(`/api/bolum/additional-invigilator-requests/${requestId}/assign`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ virtual_full_name: name }),
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) throw new Error(data?.message || "Atama başarısız");
			showMessage(data?.message || "Sanal öğretim üyesi oluşturuldu ve atandı.");
			setAdditionalVirtualName((prev) => ({ ...prev, [requestId]: "" }));
			// Atama sonrası hem talepleri hem de sınav programını güncelle
			await Promise.all([loadAdditionalInvigilatorRequests(), loadExamSchedule()]);
		} catch (e) {
			showMessage(e?.message || "Atama başarısız.");
		}
	};

	const rejectAdditionalInvigilator = async (requestId) => {
		try {
			const res = await fetch(`/api/bolum/additional-invigilator-requests/${requestId}/reject`, {
				method: "POST",
				credentials: "include",
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) throw new Error(data?.message || "Reddetme başarısız");
			showMessage(data?.message || "Talep reddedildi.");
			await loadAdditionalInvigilatorRequests();
		} catch (e) {
			showMessage(e?.message || "Talep reddedilemedi.");
		}
	};

	const handleInstructorSubmit = async (e) => {
		e.preventDefault();
		try {
			const res = await fetch("/api/bolum/instructors", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(instructorForm),
			});
			if (!res.ok) throw new Error();
			showMessage("Ogretim uyesi eklendi.");
			setInstructorForm({ user_id: "", full_name: "" });
			loadInstructors();
			loadCourses();
		} catch (e) { showMessage("Eklenemedi."); }
	};

	const handleBolumUserCreate = async (e) => {
		e.preventDefault();
		try {
			const url = isEditingUser && editingUserMeta ? `/api/bolum/users/${editingUserMeta.user_id}` : "/api/bolum/users";
			const method = isEditingUser ? "PUT" : "POST";
			const res = await fetch(url, {
				method,
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(newUserForm),
			});
			const data = await res.json();
			if (!res.ok) throw new Error(data.message || "Hata");
			showMessage(data.message || (isEditingUser ? "Kullanıcı güncellendi." : "Kullanıcı oluşturuldu."));
			setNewUserForm({ username: "", password: "", full_name: "", role: "ogretim_uyesi" });
			setIsEditingUser(false);
			setEditingUserMeta(null);
			setShowUserModal(false);
			loadInstructors();
			window.location.reload();
		} catch (e) { showMessage(isEditingUser ? "Kullanıcı güncellenemedi." : "Kullanıcı oluşturulamadı."); }
	};

	const handleInstructorDelete = async (id) => {
		if (!confirm("Silmek istediginizden emin misiniz?")) return;
		try {
			await fetch(`/api/bolum/instructors/${id}`, { method: "DELETE", credentials: "include" });
			showMessage("Ogretim uyesi silindi.");
			loadInstructors();
		} catch (e) {}
	};

	const handleStudentDelete = async (id) => {
		if (!confirm("Silmek istediginizden emin misiniz?")) return;
		try {
			await fetch(`/api/bolum/students/${id}`, { method: "DELETE", credentials: "include" });
			showMessage("Ogrenci silindi.");
			loadInstructors();
		} catch (e) {}
	};

	const handleUserExcelFileChange = async (e) => {
		const file = e.target.files[0];
		if (!file) return;
		setIsImportingUsers(true);
		const formData = new FormData();
		formData.append("file", file);
		try {
			const res = await fetch("/api/bolum/users/import", { method: "POST", credentials: "include", body: formData });
			const data = await res.json();
			if (!res.ok) throw new Error(data.message || "Import failed");
			showMessage(data.message || "Kullanıcılar başarıyla içe aktarıldı.");
			loadInstructors();
		} catch (e) { showMessage(e.message || "Excel dosyası yüklenemedi."); }
		finally { 
			setIsImportingUsers(false); 
			if (excelUserInputRef.current) excelUserInputRef.current.value = ""; 
		}
	};

	// Sınıf listelerini, kullanıcının bilgisayarından seçtiği .xls dosyalarından içe aktarma
	const handleImportClassLists = async (fileList) => {
		const files = Array.from(fileList || []);
		if (!files.length) return;
		if (!confirm("Seçilen XLS dosyalarını yüklemek istiyor musunuz?")) return;
		setIsImportingClassLists(true);
		try {
			const formData = new FormData();
			files.forEach((file) => {
				formData.append("files", file);
			});
			const res = await fetch("/api/bolum/import_class_lists", {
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
			// Olası yeni ogrenci/ders/kullanıcı verileri icin verileri tazele
			await Promise.all([loadCourses(), loadInstructors()]);
		} catch (e) {
			showMessage("Sınıf listeleri yuklenemedi.");
		} finally {
			setIsImportingClassLists(false);
			if (classListInputRef.current) classListInputRef.current.value = "";
		}
	};

	const handleCourseSubmit = async (e) => {
		e.preventDefault();
		try {
			const url = editingCourse ? `/api/bolum/courses/${editingCourse.id}` : "/api/bolum/courses";
			const method = editingCourse ? "PUT" : "POST";
			// Manuel sure secildiyse JSON'a giderken gercek dakika degerini yaz
			let payload = { ...courseForm };
			if (payload.exam_duration === "other") {
				const manualVal = parseInt(payload.manual_exam_duration, 10);
				if (!isNaN(manualVal) && manualVal > 0) {
					payload.exam_duration = String(manualVal);
				} else {
					payload.exam_duration = "60";
				}
			}
			delete payload.manual_exam_duration;
			const res = await fetch(url, {
				method,
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(payload),
			});
			if (!res.ok) throw new Error();
			showMessage(editingCourse ? "Ders guncellendi." : "Ders eklendi.");
			setEditingCourse(null);
			setCourseForm({ name: "", instructor_id: "", exam_duration: "60", manual_exam_duration: "", exam_type: "yazili", exam_exists: true, special_notes: "" });
			loadCourses();
		} catch (e) { showMessage("Ders kaydedilemedi."); }
	};

	const handleCourseDelete = async (id) => {
		if (!confirm("Silmek istediginizden emin misiniz?")) return;
		try {
			await fetch(`/api/bolum/courses/${id}`, { method: "DELETE", credentials: "include" });
			showMessage("Ders silindi.");
			loadCourses();
		} catch (e) { showMessage("Ders silinemedi."); }
	};

		const openAssignRoomModal = (course) => {
		setAssignRoomCourse(course);
		const currentName = course.assigned_classroom_name || "";
		if (currentName === "Laboratuvar") {
			setAssignRoomType("Lab");
			setAssignRoomName("Laboratuvar");
		} else if (currentName === "Dekanlık") {
			setAssignRoomType("Dean");
			setAssignRoomName("Dekanlık");
		} else if (currentName) {
			setAssignRoomType("Other");
			setAssignRoomName(currentName);
		} else {
			setAssignRoomType("None");
			setAssignRoomName("");
		}
		setShowAssignRoomModal(true);
	};

	const handleAssignRoomSubmit = async () => {
		if (!assignRoomCourse) return;
		try {
			const res = await fetch(`/api/bolum/courses/${assignRoomCourse.id}/assign-classroom`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({ classroom_name: assignRoomType === "None" ? "" : assignRoomName }),
			});
			if (!res.ok) throw new Error();
			showMessage("Derslik ataması güncellendi.");
			setShowAssignRoomModal(false);
			loadCourses();
		} catch (e) {
			showMessage("Atama yapılamadı.");
		}
	};

	const loadAvailabilities = async (instructorId) => {
		try {
			const res = await fetch(`/api/bolum/availabilities?instructor_id=${instructorId}`, { credentials: "include" });
			if (res.ok) setAvailabilities(await res.json());
		} catch (e) {}
	};

	const handleAvailSubmit = async (e) => {
		e.preventDefault();
		try {
			const res = await fetch("/api/bolum/availabilities", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify(availForm),
			});
			if (!res.ok) throw new Error();
			showMessage("Musaitlik eklendi.");
			loadAvailabilities(availForm.instructor_id);
		} catch (e) { showMessage("Eklenemedi."); }
	};

	const handleAvailDelete = async (id) => {
		if (!confirm("Silmek istediginizden emin misiniz?")) return;
		try {
			await fetch(`/api/bolum/availabilities/${id}`, { method: "DELETE", credentials: "include" });
			showMessage("Musaitlik silindi.");
			loadAvailabilities(selectedInstructor);
		} catch (e) {}
	};

	const handleDayToggle = async (dayOfWeek, isWorking) => {
		if (!selectedInstructor) return;
		try {
			const existing = availabilities.find((a) => a.day_of_week === dayOfWeek);
			// İşaretli günler: çalıştığı günlerdir (kayıt varsa çalışıyor demek)
			if (isWorking) {
				// Gün işaretlendi ve henüz kayıt yoksa, ekle
				if (!existing) {
					await fetch("/api/bolum/availabilities", {
						method: "POST",
						headers: { "Content-Type": "application/json" },
						credentials: "include",
						body: JSON.stringify({ instructor_id: selectedInstructor, day_of_week: dayOfWeek, start_time: "00:00:00", end_time: "23:59:59" }),
					});
				}
			} else if (existing) {
				// Gün işareti kaldırıldıysa, o güne ait kaydı sil
				await fetch(`/api/bolum/availabilities/${existing.id}`, { method: "DELETE", credentials: "include" });
			}
			await loadAvailabilities(selectedInstructor);
			showMessage("Müsaitlik güncellendi.");
		} catch (e) { showMessage("Müsaitlik güncellenemedi."); }
	};

	const loadExamSchedule = async () => {
		try {
			const res = await fetch("/api/exams/schedule", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setExams(data.exams || []);
			}
		} catch (e) {}
	};

	const loadPendingInvigilators = async () => {
		try {
			const res = await fetch("/api/bolum/exams/pending-invigilators", { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setPendingInvigilators(data.pending || []);
			}
		} catch (e) {}
	};

	const openCourseStudentsModal = async (course) => {
		setSelectedCourseForStudents(course);
		setShowCourseStudentsModal(true);
		setCourseEnrolledStudents(null);
		setCourseEnrolledStudentsError(null);
		try {
			const res = await fetch(`/api/bolum/courses/${course.id}/enrolled-students`, { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setCourseEnrolledStudents(data.students || []);
			} else {
				setCourseEnrolledStudents([]);
				setCourseEnrolledStudentsError("Öğrenci listesi yüklenemedi.");
			}
		} catch (e) {
			setCourseEnrolledStudents([]);
			setCourseEnrolledStudentsError("Öğrenci listesi yüklenemedi.");
		}
	};

	const openExamDetail = async (examId) => {
		setShowExamModal(true);
		setExamDetail(null);
		setExamDetailLoading(true);
		try {
			const res = await fetch(`/api/exams/${examId}/detail`, { credentials: "include" });
			if (res.ok) {
				const data = await res.json();
				setExamDetail(data);
			} else {
				setExamDetail({ error: "Detay yüklenemedi." });
			}
		} catch (e) {
			setExamDetail({ error: "Detay yüklenemedi." });
		} finally {
			setExamDetailLoading(false);
		}
	};

	// Yardımcı: Türkçe karakter destekli fontu jsPDF'ye yükleyip doc döner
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

	// PDF olarak sınav programını indir
	const downloadDeptSchedulePDF = async () => {
		const table = document.getElementById("dept-schedule-table");
		if (!table) return;

		const JsPDFCtor = (window.jspdf && window.jspdf.jsPDF) || window.jsPDF || null;
		if (!JsPDFCtor) {
			alert("PDF kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}

		const doc = await createDocWithTurkishFont(JsPDFCtor);

		// Bölüm adını başlık olarak kullan
		const departmentName = courses.length > 0 && courses[0].department_name 
			? `${courses[0].department_name} Bölümü Sınav Programı`
			: "Bölüm Sınav Programı";
		
		doc.setFontSize(14);
		doc.text(departmentName, 40, 40);

		if (typeof doc.autoTable !== "function") {
			alert("PDF tablo eklentisi (autoTable) yüklenemedi.");
			return;
		}

		const head = [[]];
		const body = [];
		const thead = table.tHead;
		if (thead && thead.rows.length > 0) {
			// Son "Detay" sütununu hariç tut (length - 1'e kadar al)
			const hCells = Array.from(thead.rows[0].cells)
				.slice(0, Math.max(0, thead.rows[0].cells.length - 1))
				.map((cell) => cell.innerText || "");
			head[0] = hCells;
		}
		for (const row of table.tBodies[0].rows) {
			const cells = Array.from(row.cells);
			const rowData = cells
				.slice(0, Math.max(0, cells.length - 1)) // son sütun "Detay" hariç
				.map((cell) => cell.innerText || "");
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
		doc.save("sinav_programi_bolum.pdf");
	};

	// Yardımcı: tabloyu CSV olarak indir
	const exportDeptScheduleToCSV = () => {
		const table = document.getElementById("dept-schedule-table");
		if (!table) return;
		let csv = "\uFEFF"; // UTF-8 BOM
		for (const row of table.rows) {
			const cells = Array.from(row.cells);
			// Son sütunu (Detay) atla
			const dataCells = cells.slice(0, Math.max(0, cells.length - 1));
			const line = dataCells.map((cell) => '"' + (cell.innerText || "").replace(/"/g, '""') + '"');
			csv += line.join(";") + "\r\n";
		}
		const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = "sinav_programi_bolum.csv";
		link.click();
	};

	// Yardımcı: bölüm sınav programını XLSX olarak indir (geniş sütunlar)
	const exportDeptScheduleToXLSX = () => {
		const table = document.getElementById("dept-schedule-table");
		if (!table) return;
		if (!window.XLSX || !XLSX.utils || !XLSX.writeFile) {
			alert("Excel kütüphanesi yüklenemedi. Lütfen sayfayı yenileyip tekrar deneyin.");
			return;
		}
		const wb = XLSX.utils.book_new();
		// HTML tablosundan, son sütunu (Detay) hariç tutarak 2D dizi oluştur
		const data = [];
		const thead = table.tHead;
		if (thead && thead.rows.length > 0) {
			const hCells = Array.from(thead.rows[0].cells)
				.slice(0, Math.max(0, thead.rows[0].cells.length - 1))
				.map((cell) => cell.innerText || "");
			data.push(hCells);
		}
		const tbody = table.tBodies[0];
		for (const row of tbody.rows) {
			const cells = Array.from(row.cells);
			const rowData = cells
				.slice(0, Math.max(0, cells.length - 1)) // son sütun "Detay" hariç
				.map((cell) => cell.innerText || "");
			data.push(rowData);
		}
		const ws = XLSX.utils.aoa_to_sheet(data);
		// Sütun genişlikleri (Tarih, Saat, Ders, Öğretim Üyesi, Derslikler)
		ws["!cols"] = [
			{ wch: 12 },
			{ wch: 18 },
			{ wch: 30 },
			{ wch: 30 },
			{ wch: 25 },
		];
		
		// Bölüm adına göre sayfa adını belirle
		const departmentName = courses.length > 0 && courses[0].department_name 
			? `${courses[0].department_name} Sinav Programi`
			: "Sinav Programi";
		
		XLSX.utils.book_append_sheet(wb, ws, departmentName.substring(0, 31)); // Excel sayfa adı en fazla 31 karakter
		XLSX.writeFile(wb, "sinav_programi_bolum.xlsx");
	};

		const renderAssignRoomModal = () => {
		if (!showAssignRoomModal || !assignRoomCourse) return null;
		return React.createElement("div", { className: "modal-overlay", onClick: () => setShowAssignRoomModal(false) },
			React.createElement("div", { className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement("div", { className: "modal-header-modern" },
					React.createElement("h4", null, "Derslik Ata"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowAssignRoomModal(false) }, "×")
				),
				React.createElement("div", { className: "modal-body-modern" },
					React.createElement("p", null, React.createElement("strong", null, "Ders: "), assignRoomCourse.name),
					React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Derslik Tipi"),
						React.createElement("div", { className: "d-flex flex-column gap-2" },
							React.createElement("label", { className: "form-check-label" },
								React.createElement("input", {
									type: "radio", className: "form-check-input me-2", name: "roomType",
									checked: assignRoomType === "None",
									onChange: () => { setAssignRoomType("None"); setAssignRoomName(""); }
								}), "Seçim Yok (Otomatik)"
							),
							React.createElement("label", { className: "form-check-label" },
								React.createElement("input", {
									type: "radio", className: "form-check-input me-2", name: "roomType",
									checked: assignRoomType === "Lab",
									onChange: () => { setAssignRoomType("Lab"); setAssignRoomName("Laboratuvar"); }
								}), "Laboratuvar"
							),
							React.createElement("label", { className: "form-check-label" },
								React.createElement("input", {
									type: "radio", className: "form-check-input me-2", name: "roomType",
									checked: assignRoomType === "Dean",
									onChange: () => { setAssignRoomType("Dean"); setAssignRoomName("Dekanlık"); }
								}), "Dekanlık"
							),
							React.createElement("label", { className: "form-check-label" },
								React.createElement("input", {
									type: "radio", className: "form-check-input me-2", name: "roomType",
									checked: assignRoomType === "Other",
									onChange: () => { setAssignRoomType("Other"); if(assignRoomName === "Laboratuvar" || assignRoomName === "Dekanlık") setAssignRoomName(""); }
								}), "Diğer"
							)
						)
					),
					assignRoomType === "Other" && React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Derslik Adı Giriniz"),
						React.createElement("input", {
							type: "text",
							className: "form-control",
							value: assignRoomName,
							onChange: (e) => setAssignRoomName(e.target.value)
						})
					)
				),
				React.createElement("div", { className: "modal-footer-modern" },
					React.createElement("button", { className: "btn btn-modern btn-secondary", onClick: () => setShowAssignRoomModal(false) }, "İptal"),
					React.createElement("button", { className: "btn btn-modern btn-primary", onClick: handleAssignRoomSubmit }, "Kaydet")
				)
			)
		);
	};

	// --- GÖRÜNÜM ---

	function renderCourses() {
		return React.createElement("div", { className: "card-modern" },
			React.createElement(
				"div",
				{ className: "d-flex justify-content-between align-items-center mb-3" },
				React.createElement("h4", { className: "mb-0" }, "Ders Yönetimi"),
				React.createElement(
					"div",
					{ className: "d-flex align-items-center gap-2" },
					React.createElement("input", {
						type: "file",
						accept: ".xls",
						multiple: true,
						style: { display: "none" },
						ref: classListInputRef,
						onChange: (e) => handleImportClassLists(e.target.files),
					}),
					React.createElement(
						"button",
						{
							type: "button",
							className: "btn btn-modern btn-outline-secondary",
							onClick: () => {
								if (classListInputRef.current && !isImportingClassLists) {
									classListInputRef.current.click();
								}
							},
							disabled: isImportingClassLists,
						},
						isImportingClassLists ? "Sınıf Listeleri Yükleniyor..." : "Sınıf Listelerini Yükle"
					)
				)
			),
			React.createElement("form", { className: "form-modern row g-3 mb-3", onSubmit: handleCourseSubmit },
				React.createElement(
					"div",
					{ className: "col-md-3" },
					React.createElement(
						"div",
						{ className: "field-modern" },
						React.createElement("span", { className: "field-icon" }, SvgIcon("book")),
						React.createElement("input", {
							className: "form-control form-control-modern",
							placeholder: "Ders Adi",
							value: courseForm.name,
							onChange: (e) => setCourseForm({ ...courseForm, name: e.target.value }),
							required: true,
						})
					)
				),
				React.createElement("div", { className: "col-md-2" },
					React.createElement(
						"div",
						{ className: "field-modern" },
						React.createElement("span", { className: "field-icon" }, SvgIcon("user")),
						React.createElement(
							"select",
							{ className: "form-select form-control-modern", value: courseForm.instructor_id, onChange: (e) => setCourseForm({ ...courseForm, instructor_id: e.target.value }), required: true },
							React.createElement("option", { value: "" }, "Ögretim Uyesi"),
							instructors.map((i) => React.createElement("option", { key: i.id, value: i.id }, i.full_name))
						)
					)
				),
				React.createElement("div", { className: "col-md-3" },
					React.createElement("div", { className: "d-flex gap-2" },
						React.createElement(
							"div",
							{ className: "field-modern", style: { flex: 1 } },
							React.createElement("span", { className: "field-icon" }, SvgIcon("clock")),
							React.createElement(
								"select",
								{
									className: "form-select form-control-modern",
									value: courseForm.exam_duration,
									onChange: (e) => setCourseForm({ ...courseForm, exam_duration: e.target.value }),
								},
								["30", "60", "90", "120"].map((d) => React.createElement("option", { key: d, value: d }, d + " dk")),
								React.createElement("option", { value: "other" }, "Diğer (dk)")
							)
						),
						courseForm.exam_duration === "other" &&
							React.createElement(
								"div",
								{ className: "field-modern", style: { flex: 1 } },
								React.createElement("span", { className: "field-icon" }, SvgIcon("clock")),
								React.createElement("input", {
									type: "number",
									min: 1,
									className: "form-control form-control-modern",
									placeholder: "Dakika",
									value: courseForm.manual_exam_duration || "",
									onChange: (e) => setCourseForm({ ...courseForm, manual_exam_duration: e.target.value }),
								})
							)
					)
				),
				React.createElement("div", { className: "col-md-2" },
					React.createElement(
						"div",
						{ className: "field-modern" },
						React.createElement("span", { className: "field-icon" }, SvgIcon("tag")),
						React.createElement(
							"select",
							{ className: "form-select form-control-modern", value: courseForm.exam_type, onChange: (e) => setCourseForm({ ...courseForm, exam_type: e.target.value }) },
							React.createElement("option", { value: "yazili" }, "Yazılı"),
							React.createElement("option", { value: "uygulama" }, "Uygulama"),
							React.createElement("option", { value: "proje" }, "Proje"),
							React.createElement("option", { value: "diger" }, "Diğer")
						)
					)
				),
				React.createElement(
					"div",
					{ className: "col-md-2" },
					React.createElement(
						"button",
						{
							type: "button",
							className: `btn btn-modern ${courseForm.exam_exists ? "btn-success" : "btn-outline-secondary"} w-100`,
							"aria-pressed": !!courseForm.exam_exists,
							onClick: () => setCourseForm({ ...courseForm, exam_exists: !courseForm.exam_exists }),
						},
						courseForm.exam_exists ? "Sınav Var" : "Sınav Yok"
					)
				),
				React.createElement("div", { className: "col-md-2" }, React.createElement("button", { type: "submit", className: "btn btn-modern btn-primary w-100" }, editingCourse ? "Güncelle" : "Ekle"))
			),
			React.createElement("table", { className: "table table-modern" },
				React.createElement("thead", null, 
					React.createElement("tr", null, 
						React.createElement("th", null, "Ders"), 
						React.createElement("th", null, "Ogretim Uyesi"), 
						React.createElement("th", null, "Ogr. Sayisi"), 
						React.createElement("th", null, "Sınav Süresi"), 
						React.createElement("th", null, "Sınav Türü"), 
						React.createElement("th", null, "Sinav"),
						React.createElement("th", null, "Özel Derslik"),
						React.createElement("th", null, "Islemler")
					)
				),
				React.createElement("tbody", null, 
					courses.map((c) => 
						React.createElement("tr", { key: c.id },
							React.createElement("td", null, c.name),
							React.createElement("td", null, c.instructor_name),
							React.createElement("td", null, c.student_count),
							React.createElement("td", null, c.exam_duration ? c.exam_duration + " dk" : "-"),
							React.createElement("td", null, 
								c.exam_type === "yazili" ? "Yazılı" :
								c.exam_type === "uygulama" ? "Uygulama" :
								c.exam_type === "proje" ? "Proje" :
								c.exam_type === "diger" ? "Diğer" : "-"
							),
							React.createElement("td", null, c.exam_exists ? "Evet" : "Hayir"),
							React.createElement("td", null, c.assigned_classroom_name || "-"),
							React.createElement("td", null, 
								React.createElement("button", {
									className: "btn btn-modern btn-primary me-1",
									onClick: () => openCourseStudentsModal(c)
								}, "Öğrenciler"),
								React.createElement("button", { 
									className: "btn btn-modern btn-warning me-1", 
									onClick: () => { 
										setEditingCourse(c); 
										const presetDurations = ["30", "60", "90", "120"]; 
										const isPreset = presetDurations.includes(String(c.exam_duration)); 
										setCourseForm({ 
											name: c.name, 
											instructor_id: c.instructor_id, 
											exam_duration: isPreset ? String(c.exam_duration) : "other", 
											manual_exam_duration: isPreset ? "" : String(c.exam_duration || ""), 
											exam_type: c.exam_type, 
											exam_exists: !!c.exam_exists, 
											special_notes: c.special_notes || "" 
										}); 
									} 
								}, "Düzenle"),
								React.createElement("button", {
									className: "btn btn-modern btn-outline-secondary me-1",
									onClick: () => openAssignRoomModal(c)
								}, "Derslik Ata"),
								React.createElement("button", { className: "btn btn-modern btn-danger", onClick: () => handleCourseDelete(c.id) }, "Sil")
							)
						)
					)
				)
			)
		);
	}

	const renderInstructors = () => {
		// Ortak kullanıcı arama filtresi (ad soyad veya kullanıcı adına göre)
		const term = userSearchTerm.trim().toLowerCase();
		const filteredInstructors = term
			? instructorsList.filter((i) =>
				(i.full_name || "").toLowerCase().includes(term) ||
				(i.username || "").toLowerCase().includes(term)
			)
			: instructorsList;
		const filteredStudents = term
			? studentsList.filter((s) =>
				(s.full_name || "").toLowerCase().includes(term) ||
				(s.username || "").toLowerCase().includes(term)
			)
			: studentsList;

		return React.createElement("div", { className: "card-modern" },
			React.createElement("div", { className: "d-flex justify-content-between align-items-center mb-3" },
				React.createElement("h4", { className: "mb-0" }, "Kullanıcı Oluştur"),
				React.createElement("div", { className: "d-flex align-items-center gap-2" },
					React.createElement("input", {
						type: "file",
						accept: ".xlsx,.xls",
						style: { display: "none" },
						ref: excelUserInputRef,
						onChange: handleUserExcelFileChange,
					}),
					React.createElement("button", {
						type: "button",
						className: "btn btn-modern btn-outline-secondary",
						onClick: () => {
							if (excelUserInputRef.current && !isImportingUsers) {
								excelUserInputRef.current.click();
							}
						},
						disabled: isImportingUsers,
					}, isImportingUsers ? "Excel Yükleniyor..." : "Excel'den Kullanıcı Yükle"),
					React.createElement("button", {
						className: "btn btn-modern btn-primary",
						onClick: () => {
							setIsEditingUser(false);
							setEditingUserMeta(null);
							setNewUserForm({ username: "", password: "", full_name: "", role: "ogretim_uyesi" });
							setShowUserModal(true);
						},
					}, "Yeni Kullanıcı Oluştur")
				)
			),
			// Ortak arama kutusu
			React.createElement(
				"div",
				{ className: "mb-3" },
				React.createElement(
					"div",
					{ className: "field-modern" },
					React.createElement(
						"span",
						{ className: "field-icon" },
						React.createElement(
							"svg",
							{
								width: 18,
								height: 18,
								viewBox: "0 0 24 24",
								fill: "none",
								xmlns: "http://www.w3.org/2000/svg",
								"aria-hidden": true,
								focusable: false,
							},
							React.createElement("circle", { cx: 11, cy: 11, r: 7, stroke: "currentColor", strokeWidth: 2 }),
							React.createElement("path", { d: "M21 21l-4.3-4.3", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" })
						)
					),
					React.createElement("input", {
						type: "text",
						className: "form-control form-control-modern",
						placeholder: "Kullanıcı ara (ad soyad veya kullanıcı adı)",
						value: userSearchTerm,
						onChange: (e) => setUserSearchTerm(e.target.value),
					})
				)
			),
			React.createElement("div", { className: "row" },
				React.createElement("div", { className: "col-md-6 mb-3" },
					React.createElement("h5", null, "Öğretim Üyeleri"),
					React.createElement("table", { className: "table table-modern" },
						React.createElement("thead", null,
							React.createElement("tr", null,
								React.createElement("th", null, "Ad Soyad"),
								React.createElement("th", null, "Kullanıcı Adı"),
								React.createElement("th", null, "İşlemler")
							)
						),
						React.createElement("tbody", null,
								filteredInstructors.map((i) =>
								React.createElement("tr", { key: i.id },
									React.createElement("td", null, i.full_name),
									React.createElement("td", null, i.username),
									React.createElement("td", null,
										React.createElement("button", {
											className: "btn btn-modern btn-warning me-2",
											onClick: () => {
												setIsEditingUser(true);
												setEditingUserMeta({ user_id: i.user_id, type: "ogretim_uyesi" });
												setNewUserForm({ username: i.username, password: "", full_name: i.full_name, role: "ogretim_uyesi" });
												setShowUserModal(true);
											},
										}, "Düzenle"),
										React.createElement("button", {
											className: "btn btn-modern btn-danger",
											onClick: () => handleInstructorDelete(i.id)
										}, "Sil")
									)
								)
							)
						)
					)
				),
				React.createElement("div", { className: "col-md-6 mb-3" },
					React.createElement("h5", null, "Öğrenciler"),
					React.createElement("table", { className: "table table-modern" },
						React.createElement("thead", null,
							React.createElement("tr", null,
								React.createElement("th", null, "Ad Soyad"),
								React.createElement("th", null, "Kullanıcı Adı"),
								React.createElement("th", null, "İşlemler")
							)
						),
						React.createElement("tbody", null,
							filteredStudents.map((s) =>
								React.createElement("tr", { key: s.id },
									React.createElement("td", null, s.full_name),
									React.createElement("td", null, s.username),
									React.createElement("td", null,
										React.createElement("button", {
											className: "btn btn-modern btn-warning me-2",
											onClick: () => {
												setIsEditingUser(true);
												setEditingUserMeta({ user_id: s.user_id, type: "ogrenci" });
												setNewUserForm({ username: s.username, password: "", full_name: s.full_name, role: "ogrenci" });
												setShowUserModal(true);
											},
										}, "Düzenle"),
										React.createElement("button", {
											className: "btn btn-modern btn-danger",
											onClick: () => handleStudentDelete(s.id)
										}, "Sil")
									)
								)
							)
						)
					)
				)
			)
		);
	};

	const renderCourseStudentsModal = () => {
		if (!showCourseStudentsModal || !selectedCourseForStudents) return null;
		const course = selectedCourseForStudents;
		const enrolledStudents = courseEnrolledStudents;

		return React.createElement("div", { className: "modal-overlay", onClick: () => setShowCourseStudentsModal(false) },
			React.createElement("div", { className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement("div", { className: "modal-header-modern" },
					React.createElement("h4", null, `Dersi Alan Öğrenciler - ${course.name}`),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowCourseStudentsModal(false) }, "×")
				),
				React.createElement("div", { className: "modal-body-modern" },
					courseEnrolledStudentsError
						? React.createElement("p", null, courseEnrolledStudentsError)
						: enrolledStudents === null
							? React.createElement("p", null, "Yükleniyor...")
							: enrolledStudents.length === 0
								? React.createElement("p", null, "Bu dersi alan öğrenci bulunmuyor.")
								: React.createElement("table", { className: "table table-modern" },
							React.createElement("thead", null,
								React.createElement("tr", null,
									React.createElement("th", null, "ID"),
									React.createElement("th", null, "Ad Soyad"),
									React.createElement("th", null, "Kullanıcı Adı")
								)
							),
							React.createElement("tbody", null,
								enrolledStudents.map((stu) =>
									React.createElement("tr", { key: stu.id },
										React.createElement("td", null, stu.id),
										React.createElement("td", null, stu.full_name),
										React.createElement("td", null, stu.username || "-")
									)
								)
							)
						)
				),
				React.createElement("div", { className: "modal-footer-modern" },
					React.createElement("button", { className: "btn btn-modern btn-secondary", onClick: () => setShowCourseStudentsModal(false) }, "Kapat")
				)
			)
		);
	};

	const renderEnrollment = () => {
		const term = enrollmentSearchTerm.trim().toLowerCase();
		const filteredEnrollmentStudents = term
			? enrollmentStudents.filter((stu) =>
				(stu.full_name || "").toLowerCase().includes(term) ||
				(stu.username || "").toLowerCase().includes(term)
			)
			: enrollmentStudents;

		const renderCourseItem = (c) => {
			const selected = new Set(studentCourseMap[selectedStudent] || []);
			const isChecked = selected.has(c.id);
			return React.createElement("div", {
				key: c.id,
				className: "list-group-item list-group-item-action d-flex align-items-center enrollment-course-item",
				"data-checked": isChecked ? "true" : "false",
				onClick: async () => {
					const current = new Set(studentCourseMap[selectedStudent] || []);
					if (isChecked) current.delete(c.id);
					else current.add(c.id);

					const newList = Array.from(current);
					setStudentCourseMap((prev) => ({ ...prev, [selectedStudent]: newList }));

					try {
						await fetch("/api/bolum/student-courses", {
							method: "POST",
							headers: { "Content-Type": "application/json" },
							credentials: "include",
							body: JSON.stringify({ student_id: selectedStudent, course_ids: newList }),
						});
						showMessage(isChecked ? "Ders kaydı silindi." : "Ders kaydı eklendi.");
						// Ders kayıtları değişince hem kayıt haritasını hem derslerdeki öğrenci sayılarını güncelle
						await Promise.all([
							loadInstructors(), // enrollmentStudents & studentCourseMap
							loadCourses(),     // courses içindeki "Ogr. Sayisi" kolonunu tazeleyelim
						]);
					} catch (err) {
						showMessage("Ders kayıtları güncellenemedi.");
					}
				}
			},
			React.createElement("input", {
				type: "checkbox",
				className: "form-check-input me-3",
				checked: isChecked,
				readOnly: true,
				style: {
					pointerEvents: "none",
					width: "20px",
					height: "20px",
					flexShrink: 0
				}
			}),
			React.createElement(
				"span",
				{ className: "enrollment-course-label" },
				c.name,
				c.department_name ? ` (${c.department_name})` : ""
			)
		);
		};

		return React.createElement("div", { className: "card-modern" },
			React.createElement("h4", { className: "mb-3" }, "Öğrenci Ders Kayıtları"),
			React.createElement("div", { className: "row" },
				// Sol: Öğrenci listesi
				React.createElement("div", { className: "col-md-4 mb-3" },
					React.createElement("h5", null, "Öğrenciler"),
						React.createElement(
							"div",
							{ className: "mb-2" },
							React.createElement(
								"div",
								{ className: "field-modern" },
								React.createElement(
									"span",
									{ className: "field-icon" },
									React.createElement(
										"svg",
										{
											width: 18,
											height: 18,
											viewBox: "0 0 24 24",
											fill: "none",
											xmlns: "http://www.w3.org/2000/svg",
											"aria-hidden": true,
											focusable: false,
										},
										React.createElement("circle", { cx: 11, cy: 11, r: 7, stroke: "currentColor", strokeWidth: 2 }),
										React.createElement("path", { d: "M21 21l-4.3-4.3", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" })
									)
								),
								React.createElement("input", {
									type: "text",
									className: "form-control form-control-modern",
									placeholder: "Öğrenci ara (ad soyad veya kullanıcı adı)",
									value: enrollmentSearchTerm,
									onChange: (e) => setEnrollmentSearchTerm(e.target.value),
								})
							)
						),
					React.createElement("div", { className: "list-group" },
						filteredEnrollmentStudents.map((stu) =>
							React.createElement("button", {
								key: stu.id,
								className: `list-group-item list-group-item-action ${selectedStudent === stu.id ? "active" : ""}`,
								onClick: () => setSelectedStudent(stu.id),
							},
								React.createElement("div", null,
									React.createElement("strong", null, stu.full_name),
									React.createElement("br"),
									React.createElement("small", { className: "text-muted" }, stu.username)
								)
							)
						)
					)
				),
				// Sağ: Seçili öğrencinin dersleri
				React.createElement("div", { className: "col-md-8" },
					selectedStudent
						? React.createElement("div", null,
								React.createElement("h5", { className: "mb-3" },
									"Kendi Bölüm Dersleri",
									React.createElement("small", { className: "text-muted ms-2" }, "(İşaretli dersler kayıtlı)")
								),
								React.createElement("div", { className: "list-group mb-4" },
									enrollmentCourses.map((c) => renderCourseItem(c))
								),
								facultyOtherCourses && facultyOtherCourses.length > 0 &&
									React.createElement("div", null,
										React.createElement("h5", { className: "mb-3" }, "Fakültedeki Diğer Dersler"),
										React.createElement("div", { className: "list-group" },
											facultyOtherCourses.map((c) => renderCourseItem(c))
										)
									)
							)
						: React.createElement("div", { className: "alert alert-info" },
							"Ders kayıtlarını görüntülemek için soldan bir öğrenci seçin."
						)
				)
			)
		);
		};

	const renderAvailabilities = () => {
		const days = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"];
		return React.createElement("div", { className: "card-modern" },
			React.createElement("h4", null, "Müsaitlik Yönetimi"),
			React.createElement("div", { className: "row" },
				React.createElement("div", { className: "col-md-4 mb-3" },
					React.createElement("h5", null, "Öğretim Üyeleri"),
					React.createElement("div", { className: "list-group" },
						instructors.map((i) =>
							React.createElement(
								"button",
								{
									key: i.id,
									type: "button",
									className: `list-group-item list-group-item-action ${selectedInstructor === i.id ? "active" : ""}`,
									onClick: () => {
										setSelectedInstructor(i.id);
										setAvailForm({ ...availForm, instructor_id: i.id });
										loadAvailabilities(i.id);
									},
								},
								i.full_name
							)
						)
					)
				),
				React.createElement("div", { className: "col-md-8" },
					selectedInstructor &&
						React.createElement("div", null,
							React.createElement("h5", null, "Haftalık Çalışma Günleri"),
							React.createElement("p", { className: "text-muted small" },
								"İşaretli günler hocanın çalıştığı günlerdir. İşareti kaldırdığınız günlerde sınav planlanmaz."
							),
							React.createElement("div", { className: "row availability-days" },
								days.map((d) => {
									const isWorking = availabilities.some((a) => a.day_of_week === d);
									return React.createElement("div", { className: "col-md-4 mb-2", key: d },
										React.createElement(
											"div",
											{
												className: `availability-day ${isWorking ? "is-working" : "is-closed"}`,
												role: "button",
												tabIndex: 0,
												"aria-pressed": isWorking,
												"data-checked": isWorking ? "true" : "false",
												onClick: () => handleDayToggle(d, !isWorking),
												onKeyDown: (e) => {
													if (e.key === "Enter" || e.key === " ") {
														e.preventDefault();
														handleDayToggle(d, !isWorking);
													}
												},
											},
											React.createElement("span", { className: "availability-day-label" }, d)
										)
									);
								})
							)
						)
				)
			)
		);
	};

	const renderSchedule = () => {
		// Bölüm adını courses listesinden al (eğer varsa)
		const departmentName = courses.length > 0 && courses[0].department_name 
			? `${courses[0].department_name} Bölümü Sınav Programı`
			: "Sınav Programı";
		const hasPendingInvigilators = (pendingInvigilators || []).length > 0;
		const hasAdditionalRequests = (additionalInvigilatorRequests || []).length > 0;
		
		return React.createElement("div", { className: "card-modern" },
			React.createElement("h4", null, departmentName),
			React.createElement("div", { className: "d-flex flex-wrap gap-2 mb-3" },
				React.createElement("button", {
					className: "btn btn-modern btn-outline-primary",
					onClick: exportDeptScheduleToXLSX,
				}, "Excel'e Aktar"),
				React.createElement("button", {
					className: "btn btn-modern btn-outline-secondary",
					onClick: downloadDeptSchedulePDF,
				}, "PDF İndir")
			),
			hasAdditionalRequests &&
				React.createElement(
					"div",
					{
						className: "alert alert-modern alert-warning",
						role: "button",
						style: { cursor: "pointer" },
						onClick: async () => {
							setShowAdditionalInvigilatorRequestsModal(true);
							await loadAdditionalInvigilatorRequests();
						},
					},
					hasAdditionalRequests
						? `Ek gözetmen talebi var (${additionalInvigilatorRequests.length}). Görüntülemek için tıklayın.`
						: "Ek gözetmen talebi var. Görüntülemek için tıklayın."
				),
			hasPendingInvigilators &&
				React.createElement(
					"div",
					{
						className: "alert alert-modern alert-warning",
						role: "button",
						style: { cursor: "pointer" },
						onClick: () => setShowPendingInvigilatorsModal(true),
					},
					"Gözetmen ataması bekleyen sınavları görüntülemek için tıklayın."
				),
			React.createElement("table", { className: "table table-modern", id: "dept-schedule-table" },
				React.createElement("thead", null,
					React.createElement("tr", null,
						React.createElement("th", null, "Tarih"),
						React.createElement("th", null, "Saat"),
						React.createElement("th", null, "Ders"),
						React.createElement("th", null, "Ogretim Uyesi"),
						React.createElement("th", null, "Derslikler"),
						React.createElement("th", null, "Detay")
					)
				),
				React.createElement("tbody", null,
					exams.map((e) =>
						React.createElement("tr", { key: e.id },
							React.createElement("td", null, e.exam_date),
							React.createElement("td", null, `${e.start_time} - ${e.end_time}`),
							React.createElement("td", null, e.course_name),
							React.createElement("td", null, e.instructor_name),
							React.createElement("td", null, e.classroom_names || "-"),
							React.createElement("td", null,
								React.createElement("button", {
									className: "btn btn-modern btn-outline-primary btn-sm",
									onClick: () => openExamDetail(e.id),
								}, "Detay")
							)
						)
					)
				)
			)
		);
	};

	const savePendingInvigilator = async (row) => {
		const key = `${row.exam_id}-${row.classroom_id}-${row.instructor_id}`;
		const full_name = (pendingInvigilatorEdits[key] || "").trim();
		if (!full_name) {
			showMessage("Lütfen gözetmen adını girin.");
			return;
		}
		setSavingInvigilators(true);
		try {
			const res = await fetch("/api/bolum/exams/assign-invigilators", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				credentials: "include",
				body: JSON.stringify({
					assignments: [
						{
							exam_id: row.exam_id,
							classroom_id: row.classroom_id,
							instructor_id: row.instructor_id,
							full_name,
						},
					],
				}),
			});
			const data = await res.json().catch(() => ({}));
			if (!res.ok) throw new Error(data.message || "Güncellenemedi");
			showMessage("Gözetmen güncellendi.");
			setPendingInvigilatorEdits((prev) => {
				const next = { ...prev };
				delete next[key];
				return next;
			});
			await Promise.all([loadPendingInvigilators(), loadExamSchedule()]);
		} catch (e) {
			showMessage(e?.message || "Gözetmen güncellenemedi.");
		} finally {
			setSavingInvigilators(false);
		}
	};

	const renderPendingInvigilatorsModal = () => {
		if (!showPendingInvigilatorsModal) return null;
		return React.createElement(
			"div",
			{ className: "modal-overlay", onClick: () => setShowPendingInvigilatorsModal(false) },
			React.createElement(
				"div",
				{
					className: "modal-content-modern",
					onClick: (e) => e.stopPropagation(),
					// Modal küçük görünmesin: genişlik + yükseklik artır
					style: { width: "min(1100px, 96vw)", maxWidth: "1100px" },
				},
				React.createElement(
					"div",
					{ className: "modal-header-modern" },
					React.createElement("h4", null, "Gözetmen Ataması Bekleyen Sınavlar"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowPendingInvigilatorsModal(false) }, "×")
				),
				React.createElement(
					"div",
					// İçerik uzun olabiliyor: gövdeyi büyüt + scroll
					{ className: "modal-body-modern", style: { maxHeight: "70vh", overflowY: "auto" } },
					(pendingInvigilators || []).length === 0
						? React.createElement("div", null, "Bekleyen gözetmen ataması yok.")
						: React.createElement(
							"table",
							{ className: "table table-modern" },
							React.createElement(
								"thead",
								null,
								React.createElement(
									"tr",
									null,
									React.createElement("th", null, "Tarih"),
									React.createElement("th", null, "Saat"),
									React.createElement("th", null, "Ders"),
									React.createElement("th", null, "Derslik"),
									React.createElement("th", null, "Mevcut"),
									React.createElement("th", null, "Yeni İsim"),
									React.createElement("th", null, "")
								)
							),
							React.createElement(
								"tbody",
								null,
								(pendingInvigilators || []).map((row) => {
									const key = `${row.exam_id}-${row.classroom_id}-${row.instructor_id}`;
									const editVal = pendingInvigilatorEdits[key] || "";
									return React.createElement(
										"tr",
										{ key },
										React.createElement("td", null, row.exam_date),
										React.createElement("td", null, `${row.start_time} - ${row.end_time}`),
										React.createElement("td", null, row.course_name),
										React.createElement("td", null, row.classroom_name),
										React.createElement("td", null, row.invigilator_name),
										React.createElement(
											"td",
											null,
											React.createElement("input", {
												className: "form-control",
												value: editVal,
												onChange: (e) => setPendingInvigilatorEdits((prev) => ({ ...prev, [key]: e.target.value })),
												placeholder: "Ad Soyad",
											})
										),
										React.createElement(
											"td",
											null,
											React.createElement(
												"button",
												{
													className: "btn btn-modern btn-outline-primary btn-sm",
													disabled: savingInvigilators,
													onClick: () => savePendingInvigilator(row),
												},
												"Kaydet"
											)
										)
									);
								})
							)
						)
				),
				React.createElement(
					"div",
					{ className: "modal-footer-modern" },
					React.createElement("button", { className: "btn btn-modern btn-secondary", onClick: () => setShowPendingInvigilatorsModal(false) }, "Kapat")
				)
			)
		);
	};

const renderAdditionalInvigilatorRequestsModal = () => {
    if (!showAdditionalInvigilatorRequestsModal) return null;
    const reqs = additionalInvigilatorRequests || [];

    return React.createElement(
        "div",
        { className: "modal-overlay", onClick: () => setShowAdditionalInvigilatorRequestsModal(false) },
        React.createElement(
            "div",
            { 
                className: "modal-content-modern", 
                onClick: (e) => e.stopPropagation(), 
                style: { width: "min(980px, 95vw)", maxWidth: "95vw" } 
            },
            React.createElement(
                "div",
                { className: "modal-header-modern" },
                React.createElement("h4", null, "Ek Gözetmen Talepleri"),
                React.createElement(
                    "button",
                    { className: "btn-close-modern", onClick: () => setShowAdditionalInvigilatorRequestsModal(false) },
                    "×"
                )
            ),
            React.createElement(
                "div",
                { className: "modal-body-modern", style: { maxHeight: "70vh", overflowY: "auto" } },
                additionalInvigilatorRequestsLoading
                    ? React.createElement("div", null, "Yükleniyor...")
                    : reqs.length === 0
                        ? React.createElement("div", null, "Bekleyen ek gözetmen talebi yok.")
                        : reqs.map((r) =>
                            React.createElement(
                                "div",
                                { key: r.id, className: "card-modern mb-3" },
                                // Bilgi Alanı
                                React.createElement("h5", { className: "mb-1" }, r.course_name),
                                React.createElement(
                                    "div",
                                    { className: "mb-3" },
                                    React.createElement("div", null, React.createElement("strong", null, "Sınav: "), `${r.exam_date} ${r.start_time} - ${r.end_time}`),
                                    React.createElement("div", null, React.createElement("strong", null, "Derslik: "), r.classroom_name),
                                    React.createElement("div", null, React.createElement("strong", null, "İsteyen: "), r.requested_by_name),
                                    React.createElement(
                                        "div",
                                        null,
                                        React.createElement("strong", null, "Mevcut gözetmen(ler): "),
                                        r.current_invigilators && r.current_invigilators.length > 0 ? r.current_invigilators.join(", ") : "-"
                                    )
                                ),
                                // Aksiyon Alanı (Grid/Flex Yapısı)
                                React.createElement(
                                    "div",
                                    { className: "d-flex flex-column gap-3" },
                                    
                                    // 1. SATIR: Mevcut Öğretim Üyesi
                                    React.createElement(
                                        "div",
                                        { className: "d-flex flex-wrap gap-2 align-items-end" },
                                        React.createElement(
                                            "div",
                                            { style: { minWidth: 260 } },
                                            React.createElement("label", { className: "form-label" }, "Mevcut öğretim üyesi ata"),
                                            React.createElement(
                                                "select",
                                                {
                                                    className: "form-select",
                                                    value: additionalAssignSelection[r.id] || "",
                                                    onChange: (e) => setAdditionalAssignSelection((prev) => ({ ...prev, [r.id]: e.target.value })),
                                                },
                                                React.createElement("option", { value: "" }, "Seçiniz..."),
                                                (allInstructorsList || []).map((i) => React.createElement("option", { key: i.id, value: i.id }, i.full_name))
                                            )
                                        ),
                                        React.createElement(
                                            "button",
                                            { className: "btn btn-modern btn-outline-primary", onClick: () => assignAdditionalInvigilator(r.id) },
                                            "Ata"
                                        )
                                    ),

                                    // 2. SATIR: Sistemde Olmayan + Reddet (En Sağda)
                                    React.createElement(
                                        "div",
                                        { className: "d-flex flex-wrap gap-2 align-items-end justify-content-between" },
                                        // Sol Grup: Input ve Oluştur Butonu
                                        React.createElement(
                                            "div",
                                            { className: "d-flex flex-wrap gap-2 align-items-end" },
                                            React.createElement(
                                                "div",
                                                { style: { minWidth: 260 } },
                                                React.createElement("label", { className: "form-label" }, "Sistemde bulunmayan öğretim üyesi"),
                                                React.createElement("input", {
                                                    type: "text",
                                                    className: "form-control",
                                                    placeholder: "Ad Soyad",
                                                    value: additionalVirtualName[r.id] || "",
                                                    onChange: (e) => setAdditionalVirtualName((prev) => ({ ...prev, [r.id]: e.target.value })),
                                                })
                                            ),
                                            React.createElement(
                                                "button",
                                                { className: "btn btn-modern btn-outline-secondary", onClick: () => createVirtualAndAssignAdditionalInvigilator(r.id) },
                                                "Oluştur ve ata"
                                            )
                                        ),
                                        // Sağ Grup: Reddet Butonu
                                        React.createElement(
                                            "button",
                                            { className: "btn btn-modern btn-danger", onClick: () => rejectAdditionalInvigilator(r.id) },
                                            "Reddet"
                                        )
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
                    { className: "btn btn-modern btn-secondary", onClick: () => setShowAdditionalInvigilatorRequestsModal(false) },
                    "Kapat"
                )
            )
        )
    );
};

	const renderExamDetailModal = () => {
		if (!showExamModal) return null;
		const data = examDetail;
		const exam = data && data.exam ? data.exam : null;
		const classrooms = data && data.classrooms ? data.classrooms : [];
		return React.createElement("div", { className: "modal-overlay", onClick: () => setShowExamModal(false) },
			React.createElement("div", { className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement("div", { className: "modal-header-modern" },
					React.createElement("h4", null, "Sınav Detayı"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowExamModal(false) }, "×")
				),
				React.createElement("div", { className: "modal-body-modern" },
					examDetailLoading && React.createElement("div", null, "Yükleniyor..."),
					!examDetailLoading && !exam && !data?.error && React.createElement("div", null, "Veri bulunamadı."),
					!examDetailLoading && data?.error && React.createElement("div", { className: "alert alert-modern alert-danger" }, data.error),
					!examDetailLoading && exam && React.createElement(React.Fragment, null,
						React.createElement("div", { className: "mb-3" },
							React.createElement("p", null, React.createElement("strong", null, "Tarih: "), exam.exam_date),
							React.createElement("p", null, React.createElement("strong", null, "Saat: "), `${exam.start_time} - ${exam.end_time}`),
							React.createElement("p", null, React.createElement("strong", null, "Ders: "), exam.course_name),
							React.createElement("p", null, React.createElement("strong", null, "Sınav Süresi: "), (exam.exam_duration || "") + " dk"),
							React.createElement("p", null, React.createElement("strong", null, "Bölüm: "), exam.department_name),
							React.createElement("p", null, React.createElement("strong", null, "Fakülte: "), exam.faculty_name)
						),
						classrooms.map((c) =>
							React.createElement("div", { key: c.classroom_id, className: "mb-3" },
								React.createElement("h5", { className: "mb-1" }, c.classroom_name),
								React.createElement("p", null,
									React.createElement("strong", null, "Gözetmen(ler): "),
									c.invigilators && c.invigilators.length > 0 ? c.invigilators.join(", ") : "-"
								),
								React.createElement("div", null,
									React.createElement("strong", null, "Öğrenciler:"),
									c.students && c.students.length > 0
										? React.createElement("ul", { className: "mt-1" }, c.students.map((s) => React.createElement("li", { key: s.student_id }, s.full_name)))
										: React.createElement("p", { className: "mt-1" }, "Öğrenci atanmadı.")
								)
							)
						)
					)
				),
				React.createElement("div", { className: "modal-footer-modern" },
					React.createElement("button", { className: "btn btn-modern btn-secondary", onClick: () => setShowExamModal(false) }, "Kapat")
				)
			)
		);
	};

	const renderUserModal = () => {
		if (!showUserModal) return null;
		return React.createElement("div", { className: "modal-overlay", onClick: () => setShowUserModal(false) },
			React.createElement("div", { className: "modal-content-modern", onClick: (e) => e.stopPropagation() },
				React.createElement("div", { className: "modal-header-modern" },
					React.createElement("h4", null, isEditingUser ? "Kullanıcıyı Düzenle" : "Yeni Kullanıcı Oluştur"),
					React.createElement("button", { className: "btn-close-modern", onClick: () => setShowUserModal(false) }, "×")
				),
				React.createElement("form", { onSubmit: handleBolumUserCreate, className: "modal-body-modern" },
					React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Kullanıcı Adı"),
						React.createElement("input", {
							type: "text",
							className: "form-control",
							value: newUserForm.username,
							onChange: (e) => setNewUserForm({ ...newUserForm, username: e.target.value }),
							required: true,
							autoFocus: true
						})
					),
					React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Şifre"),
						React.createElement("input", {
							type: "password",
							className: "form-control",
							value: newUserForm.password,
							onChange: (e) => setNewUserForm({ ...newUserForm, password: e.target.value }),
							required: true
						})
					),
					React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Ad Soyad"),
						React.createElement("input", {
							type: "text",
							className: "form-control",
							value: newUserForm.full_name,
							onChange: (e) => setNewUserForm({ ...newUserForm, full_name: e.target.value }),
							required: true
						})
					),
					React.createElement("div", { className: "mb-3" },
						React.createElement("label", { className: "form-label" }, "Rol"),
						React.createElement("select", {
							className: "form-select",
							value: newUserForm.role,
							onChange: (e) => setNewUserForm({ ...newUserForm, role: e.target.value })
						},
							React.createElement("option", { value: "ogretim_uyesi" }, "Öğretim Üyesi"),
							React.createElement("option", { value: "ogrenci" }, "Öğrenci")
						)
					),
					React.createElement("div", { className: "modal-footer-modern" },
						React.createElement("button", {
							type: "button",
							className: "btn btn-modern btn-secondary",
							onClick: () => setShowUserModal(false)
						}, "İptal"),
						React.createElement("button", {
							type: "submit",
							className: "btn btn-modern btn-primary"
						}, isEditingUser ? "Kaydet" : "Oluştur")
					)
				)
			)
		);
	};

	if (loading) return React.createElement("div", { className: "loading-modern" }, React.createElement("div", { className: "spinner" }));

	return React.createElement("div", { className: "admin-dashboard" },
		React.createElement("header", { className: "dashboard-header" },
			React.createElement("h2", null, "Bölüm Yetkilisi Paneli"),
			React.createElement("div", { className: "user-info-header" },
				React.createElement(
					"div",
					{ className: "user-chip" },
					React.createElement("span", { className: "user-avatar" }, getInitials(currentUser?.full_name)),
					React.createElement("span", null, currentUser?.full_name ? `Hoş geldiniz, ${currentUser.full_name}` : "Hoş geldiniz")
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
				React.createElement("button", { onClick: handleLogout, className: "btn btn-modern btn-secondary ms-3" }, "Çıkış")
			)
		),
		React.createElement("div", { className: "dashboard-content" },
			message && React.createElement(
				"div",
				{ className: "alert alert-modern alert-info", style: { position: "relative", paddingRight: 44 } },
				React.createElement("div", null, message),
				React.createElement(
					"button",
					{
						type: "button",
						className: "btn btn-modern btn-outline-secondary btn-sm",
						style: { position: "absolute", top: 8, right: 8, lineHeight: 1, padding: "4px 10px" },
						"aria-label": "Bildirimi kapat",
						onClick: () => setMessage(null),
					},
					"×"
				)
			),
			React.createElement("div", { className: "nav nav-tabs-modern mb-3" },
				["courses", "instructors", "enrollment", "availabilities", "schedule"].map(tab => 
					React.createElement("button", { key: tab, className: `nav-link ${activeTab === tab ? "active" : ""}`, onClick: () => setActiveTab(tab) }, 
						{ courses: "Dersler", instructors: "Kullanıcılar", enrollment: "Ders Kayıt", availabilities: "Müsaitlikler", schedule: "Sınav Programı" }[tab]
					)
				)
			),
			activeTab === "courses" && renderCourses(),
			activeTab === "instructors" && renderInstructors(),
			activeTab === "enrollment" && renderEnrollment(),
			activeTab === "availabilities" && renderAvailabilities(),
			activeTab === "schedule" && renderSchedule()
		),
		renderCourseStudentsModal(),
		renderAssignRoomModal(),
		renderUserModal(),
		renderExamDetailModal(),
		renderPendingInvigilatorsModal(),
		renderAdditionalInvigilatorRequestsModal(),
		renderIntroPromptModal(),
		renderIntroOverlay()
	);
}

const deptRoot = document.getElementById("root");
if (deptRoot) {
	ReactDOM.createRoot(deptRoot).render(React.createElement(DepartmentHeadDashboard));
}