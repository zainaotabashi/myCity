USE myCity;
CREATE TABLE Users (
    userID INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(50) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL
);

CREATE TABLE Categories (
    categoryID INT PRIMARY KEY AUTO_INCREMENT,
    categoryName VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE Places (
    placeID INT PRIMARY KEY AUTO_INCREMENT,
    googlePlaceID VARCHAR(255) UNIQUE,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    address VARCHAR(255),
    latitude DECIMAL(10, 8),
    longitude DECIMAL(11, 8),
    category VARCHAR(50),
    photoName VARCHAR(500)
);

CREATE TABLE Events (
    eventID INT PRIMARY KEY AUTO_INCREMENT,
    placeID INT,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    eventDate DATE,
    endDate DATE,
    startTime TIME,
    endTime TIME,
    sourceName VARCHAR(100),
    sourceURL VARCHAR(500),
    category VARCHAR(50),
    address VARCHAR(255),
    imageURL VARCHAR(500),
    isHoliday BOOLEAN NOT NULL DEFAULT FALSE,
    holidayName VARCHAR(100),
    FOREIGN KEY (placeID)
        REFERENCES Places(placeID),
    INDEX idx_events_sourceURL (sourceURL),
    INDEX idx_events_date (eventDate)
);

CREATE TABLE Favorites (
    favoriteID INT PRIMARY KEY AUTO_INCREMENT,
    userID INT NOT NULL,
    placeID INT NOT NULL,
    FOREIGN KEY (userID)
        REFERENCES Users(userID),
    FOREIGN KEY (placeID)
        REFERENCES Places(placeID),
    UNIQUE(userID, placeID)
);

CREATE TABLE CheckIns (
    checkinID INT PRIMARY KEY AUTO_INCREMENT,
    userID INT NOT NULL,
    placeID INT NOT NULL,
    checkinTime DATETIME NOT NULL,
    FOREIGN KEY (userID)
        REFERENCES Users(userID),
    FOREIGN KEY (placeID)
        REFERENCES Places(placeID)
);

CREATE TABLE Promotions (
    promotionID INT PRIMARY KEY AUTO_INCREMENT,
    placeID INT NOT NULL,
    title VARCHAR(100) NOT NULL,
    description TEXT,
    startDate DATE,
    endDate DATE,
    FOREIGN KEY (placeID)
        REFERENCES Places(placeID)
);

CREATE TABLE Itineraries (
    itineraryID INT PRIMARY KEY AUTO_INCREMENT,
    userID INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    itineraryDate DATE,
    FOREIGN KEY (userID)
        REFERENCES Users(userID)
);
CREATE TABLE ItineraryStops (
    stopID INT PRIMARY KEY AUTO_INCREMENT,
    itineraryID INT NOT NULL,
    placeID INT NOT NULL,
    stopOrder INT NOT NULL,
    startTime TIME,
    durationMinutes INT,
    FOREIGN KEY (itineraryID)
        REFERENCES Itineraries(itineraryID),
    FOREIGN KEY (placeID)
        REFERENCES Places(placeID)
);